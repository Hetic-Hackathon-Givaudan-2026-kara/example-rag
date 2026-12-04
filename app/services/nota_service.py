"""Nota : Qwen comprend la demande et rédige ; il ne calcule rien.

Les vocabulaires (familles, notes, produits…) viennent de l'appelant, qui les tient du moteur de règles :
ce service ne connaît aucune valeur en dur et ne peut renvoyer qu'une valeur de ces listes. Chaque critère
doit être justifié par les mots exacts de la demande ; sans ces mots, il est écarté (anti-invention).
Toute panne du modèle est renvoyée en 503 : rien n'est masqué.
"""

import json
import time
from typing import Any

from app.clients.protocols import LLMClient
from app.core.errors import ModelError
from app.schemas.nota import (
    SuggestRequest,
    SuggestResponse,
    SynthesisRequest,
    SynthesisResponse,
    UnderstandRequest,
    UnderstandResponse,
    VocabItem,
)
from app.services.text import literal_part, plain

SINGLE_SLOTS = ("universe", "family", "product", "format", "natural", "target", "stage")
LIST_SLOTS = ("notes", "claims", "profile")
LANGS = {"fr": "français", "en": "anglais", "de": "allemand", "es": "espagnol", "it": "italien"}


def call_model(llm: LLMClient, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]:
    try:
        return llm.chat_json_strict(messages, schema)
    except ModelError as error:
        raise ModelError(f"Modèle {llm.model} indisponible : {error}") from error


UNDERSTAND_PROMPT = """Tu lis la demande d'un client B2B qui veut un arôme alimentaire pour l'un de ses produits
(boisson, produit laitier ou dessert, nutrition sportive, confiserie ou biscuiterie, produit salé).
La demande peut être en français, anglais, allemand, espagnol ou italien.
Pour chaque critère, choisis uniquement un identifiant de la liste fournie, ou null s'il n'est pas exprimé.
Ne devine rien : un critère absent de la demande reste null (ou liste vide).
- universe : l'univers du produit, seulement si le produit est nommé (yaourt, glace → laitier ; barre ou shake
  protéiné → nutrition ; bonbons, chocolat, biscuits → confiserie ; sauce, chips, marinade → sale ; eau, soda,
  thé glacé → boissons). Une simple saveur (chocolat, café) n'est pas un produit : universe reste null.
- notes : les saveurs citées (fraise, vanille…), traduites vers les identifiants de la liste, 4 au plus.
  Une saveur qui n'est PAS dans la liste (whisky, bacon, fumé…) ne doit jamais être remplacée par une
  autre : laisse notes vide et recopie-la telle quelle dans custom.
- family : seulement si la demande nomme une famille sans saveur précise (ex. « agrumes », \
« quelque chose d'exotique »).
- natural : "exige" si le client veut du naturel ou du bio, "indifferent" s'il dit que ça lui est égal.
- claims : végan, halal, sans sucre, bio… seulement si c'est demandé.
- unitsPerYear : nombre d'unités (bouteilles, sachets, canettes) par an, si un volume est donné, sinon null.
Dans "evidence", recopie pour chaque critère retenu un court extrait (1 à 4 mots) COPIÉ MOT POUR MOT de la demande,
sans rien reformuler ni compléter : c'est vérifié, un extrait qui ne figure pas tel quel dans la demande fait
rejeter le critère. Exemple : pour « un arôme qui rappelle la limonade de grand-mère », l'extrait est « limonade ».
"""

UNDERSTAND_EXAMPLES: list[tuple[str, dict[str, Any]]] = [
    (
        "Strawberry flavour for our vegan protein shake powder, about 20,000 pouches a year, natural please",
        {
            "universe": "nutrition", "notes": ["fraise"], "family": None, "product": "boisson-proteinee",
            "format": "poudre", "natural": "exige", "target": None, "stage": None, "claims": ["vegan"],
            "profile": [], "unitsPerYear": 20000, "custom": None,
            "evidence": {"universe": "protein shake", "notes": "Strawberry", "product": "protein shake",
                         "format": "powder", "natural": "natural", "claims": "vegan"},
        },
    ),
    (
        "On lance une eau pétillante pour les enfants, un goût d'agrumes pas trop acide",
        {
            "universe": "boissons", "notes": [], "family": "agrumes", "product": "eau-aromatisee", "format": None,
            "natural": None, "target": "famille", "stage": "lancement", "claims": [], "profile": [],
            "unitsPerYear": None, "custom": None,
            "evidence": {"universe": "eau pétillante", "family": "agrumes", "product": "eau pétillante",
                         "target": "enfants", "stage": "On lance"},
        },
    ),
    (
        "Des bonbons framboise, citron et menthe pour les enfants, sans sucre",
        {
            "universe": "confiserie", "notes": ["framboise", "citron", "menthe"], "family": None, "product": None,
            "format": None, "natural": None, "target": "famille", "stage": None, "claims": ["sans-sucre"],
            "profile": [], "unitsPerYear": None, "custom": None,
            "evidence": {"universe": "bonbons", "notes": "framboise, citron et menthe", "target": "enfants",
                         "claims": "sans sucre"},
        },
    ),
    (
        "Un goût de bacon grillé pour notre boisson protéinée",
        {
            "universe": "nutrition", "notes": [], "family": None, "product": "boisson-proteinee", "format": None,
            "natural": None, "target": None, "stage": None, "claims": [], "profile": [],
            "unitsPerYear": None, "custom": "bacon grillé",
            "evidence": {"universe": "boisson protéinée", "product": "boisson protéinée"},
        },
    ),
]


VERIFY_PROMPT = (
    "Pour chaque saveur proposée, réponds true seulement si les mots du client désignent cette saveur ou un "
    "aliment qui la contient évidemment (ex. « limonade » contient du citron, « mojito » contient de la menthe). "
    "Réponds false si c'est une simple association d'idées ou une saveur différente (ex. « bière » ne contient "
    "ni pomme ni miel)."
)


def verify_notes(quote: str, notes: list[str], labels: dict[str, str], llm: LLMClient) -> list[str]:
    """Seconde lecture : le modèle confirme, note par note, que les mots du client désignent bien la saveur.
    Les notes nommées en toutes lettres dans la citation sont gardées sans poser la question."""
    literal = [n for n in notes if plain(labels.get(n, n)) in plain(quote)]
    doubtful = [n for n in notes if n not in literal]
    if not doubtful:
        return notes
    names = {labels.get(n, n): n for n in doubtful}
    schema: dict[str, Any] = {
        "type": "object", "properties": {name: {"type": "boolean"} for name in names}, "required": [*names]
    }
    raw = call_model(llm, [{"role": "system", "content": VERIFY_PROMPT},
                      {"role": "user", "content": f"Mots du client : « {quote} ». Saveurs proposées : "
                                                  + ", ".join(names)}], schema)
    confirmed = {names[name] for name, ok in raw.items() if ok is True and name in names}
    return [n for n in notes if n in literal or n in confirmed]


UNIVERSE_PROMPT = (
    "Le client B2B veut aromatiser l'un de ses produits. Recopie mot pour mot le nom de ce produit tel qu'il "
    "figure dans la demande, dans sa langue et sans le traduire (« sauce barbecue », « Joghurt », « biscuit »), "
    "puis choisis son univers. "
    "Une saveur seule (chocolat, café, fraise) n'est pas un produit : si aucun produit n'est nommé, "
    "réponds null aux deux. Univers : "
)


UNIVERSE_EXAMPLES: list[tuple[str, dict[str, Any]]] = [
    ("Une glace vanille pécan pour l'été", {"produit": "glace", "universe": "laitier"}),
    ("Chocolat noisette pour une barre protéinée", {"produit": "barre protéinée", "universe": "nutrition"}),
    ("Des bonbons fraise pour les enfants", {"produit": "bonbons", "universe": "confiserie"}),
    ("Je cherche du chocolat et du café, naturel", {"produit": None, "universe": None}),
]


def read_universe(text: str, items: list[VocabItem], llm: LLMClient) -> tuple[str, str] | None:
    """Seconde lecture, ciblée : quel produit le client nomme, et dans quel univers il se range.
    Une seule question au modèle (le petit modèle mélange les critères quand il doit tous les remplir).
    Le nom du produit doit figurer tel quel dans la demande, sinon rien n'est retenu."""
    ids = [item.id for item in items]
    schema: dict[str, Any] = {"type": "object", "properties": {"produit": {"type": ["string", "null"], "maxLength": 60},
                                               "universe": {"enum": [*ids, None]}},
              "required": ["produit", "universe"]}
    messages = [{"role": "system", "content": UNIVERSE_PROMPT
                 + "; ".join(f"{item.id} = {item.label}" for item in items)}]
    for example, answer in UNIVERSE_EXAMPLES:
        if answer["universe"] is None or answer["universe"] in ids:
            messages += [{"role": "user", "content": example},
                         {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}]
    raw = call_model(llm, messages + [{"role": "user", "content": text}], schema)
    quote = literal_part(str(raw.get("produit") or ""), text)
    universe = raw.get("universe")
    return (universe, quote) if quote and universe in ids else None


def understand_schema(vocab: dict[str, list[VocabItem]]) -> dict[str, Any]:
    def ids(slot: str) -> list[str]:
        return [item.id for item in vocab.get(slot, [])]

    properties: dict[str, Any] = {}
    for slot in SINGLE_SLOTS:
        properties[slot] = {"enum": [*ids(slot), None]}
    for slot in LIST_SLOTS:
        properties[slot] = {"type": "array", "items": {"enum": ids(slot)}} if ids(slot) else {
            "type": "array", "maxItems": 0}
    properties["unitsPerYear"] = {"type": ["integer", "null"]}
    properties["custom"] = {"type": ["string", "null"], "maxLength": 40}
    properties["evidence"] = {"type": "object", "additionalProperties": {"type": "string"}}
    return {"type": "object", "properties": properties, "required": [*properties]}


def understand(body: UnderstandRequest, llm: LLMClient) -> UnderstandResponse:
    """Transforme la demande libre en critères du moteur, chacun justifié par une citation du texte."""
    started = time.monotonic()
    lists = "\n".join(
        f"{slot} : " + ", ".join(f"{item.id} ({item.label})" for item in items) for slot, items in body.vocab.items()
    )
    messages = [{"role": "system", "content": UNDERSTAND_PROMPT + "\nValeurs permises :\n" + lists}]
    for text, answer in UNDERSTAND_EXAMPLES:
        messages += [{"role": "user", "content": text},
                     {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}]
    messages.append({"role": "user", "content": body.text})
    raw = call_model(llm, messages, understand_schema(body.vocab))

    allowed = {slot: {item.id for item in items} for slot, items in body.vocab.items()}
    evidence_raw = raw.get("evidence")
    evidence_in = evidence_raw if isinstance(evidence_raw, dict) else {}
    slots: dict[str, Any] = {}
    evidence: dict[str, str] = {}
    rejected: list[str] = []
    for slot in (*SINGLE_SLOTS, *LIST_SLOTS):
        value = raw.get(slot)
        if slot in LIST_SLOTS:
            value = list(dict.fromkeys(v for v in value if v in allowed.get(slot, set()))) if isinstance(
                value, list) else []
            if not value:
                continue
        elif value not in allowed.get(slot, set()):
            continue
        quote = literal_part(str(evidence_in.get(slot) or ""), body.text)
        if not quote:
            rejected.append(slot)
            continue
        slots[slot] = value
        evidence[slot] = quote
    # Les notes que le modèle a déduites (et non lues) sont revérifiées ; sans confirmation, la saveur
    # demandée est gardée telle quelle comme saveur hors catalogue, pour l'expert.
    if slots.get("notes"):
        labels = {item.id: item.label for item in body.vocab.get("notes", [])}
        kept = verify_notes(evidence["notes"], slots["notes"], labels, llm)
        if kept:
            slots["notes"] = kept
        else:
            rejected.append("notes")
            raw["custom"] = raw.get("custom") or evidence["notes"]
            del slots["notes"], evidence["notes"]
    # L'univers est relu à part (read_universe) : c'est cette lecture ciblée qui fait foi.
    if body.vocab.get("universe"):
        first_reading = slots.pop("universe", None)
        evidence.pop("universe", None)
        focused = read_universe(body.text, body.vocab["universe"], llm)
        if focused:
            slots["universe"], evidence["universe"] = focused
            if "universe" in rejected:
                rejected.remove("universe")
        elif first_reading and "universe" not in rejected:
            rejected.append("universe")
    custom = raw.get("custom")
    custom = literal_part(custom, body.text) if isinstance(custom, str) else None
    if custom and not slots.get("notes"):
        slots["custom"] = custom[:60]
        evidence["custom"] = custom[:60]
    units = raw.get("unitsPerYear")
    if isinstance(units, int) and 0 < units < 1_000_000_000:
        slots["unitsPerYear"] = units
    return UnderstandResponse(slots=slots, evidence=evidence, rejected=rejected, model=llm.model,
                              elapsed_ms=int((time.monotonic() - started) * 1000))


def suggest(body: SuggestRequest, llm: LLMClient) -> SuggestResponse:
    """Rapproche une saisie libre (« Autre… ») de l'option la plus proche, sans en inventer."""
    options = ", ".join(f"{o.id} ({o.label})" for o in body.options)
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {"value": {"enum": [*(o.id for o in body.options), None]}, "confident": {"type": "boolean"}},
        "required": ["value", "confident"],
    }
    messages = [
        {"role": "system", "content": (
            f"Le client a tapé une valeur libre pour le critère « {body.slot} ». Choisis l'option qui veut dire "
            "la même chose (synonyme, traduction, faute de frappe), ou null si aucune ne correspond vraiment. "
            "confident vaut true seulement si le sens est le même. Options : " + options)},
        {"role": "user", "content": body.text},
    ]
    raw = call_model(llm, messages, schema)
    value = raw.get("value") if raw.get("value") in {o.id for o in body.options} else None
    return SuggestResponse(value=value, confident=bool(raw.get("confident")) and value is not None,
                           model=llm.model)


def synthesis(body: SynthesisRequest, llm: LLMClient) -> SynthesisResponse:
    """Rédige, pour l'expert Givaudan, la synthèse d'une demande que le catalogue ne couvre pas."""
    facts: dict[str, Any] = {
        "demande du client": body.verbatim,
        "langue du client": LANGS.get((body.lang or "fr")[:2], "français"),
        "ce que le client a exprimé": body.understood,
        "questions à poser au client (il n'a rien dit à ce sujet)": body.missing,
        "références du catalogue les plus proches (pistes non validées)": body.considered,
        "mot du client": body.note,
    }
    schema: dict[str, Any] = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
    messages = [
        {"role": "system", "content": (
            "Tu es assistant commercial chez un fabricant d'arômes. Rédige en français, en 3 à 4 phrases, la "
            "synthèse de cette demande pour l'expert qui va rappeler le client : ce qu'il veut, pour quel produit, "
            "les questions à lui poser et les pistes du catalogue. N'invente aucun chiffre, prix ni délai, "
            "et n'attribue au client aucun souhait qui ne figure pas dans « ce que le client a exprimé ».")},
        {"role": "user", "content": json.dumps(facts, ensure_ascii=False)},
    ]
    text = str(call_model(llm, messages, schema).get("text") or "").strip()
    if not text:
        raise ModelError("Le modèle n'a pas rédigé de synthèse")
    return SynthesisResponse(text=text[:1500], model=llm.model)
