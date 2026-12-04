"""Mise à jour du brief : le LLM lit le goût et l'application, des règles lisent le reste."""

import difflib
import re
from typing import Any

from app.clients.protocols import LLMClient
from app.schemas.brief import BriefRequest, LiveBrief
from app.services.text import normalize

BRIEF_FIELDS = ["application", "profil_olfactif", "volume", "prix_cible", "allergenes", "contraintes"]
# Le LLM n'extrait que ces deux champs ; les autres viennent de règles (pas d'invention de chiffres)
LLM_FIELDS = ["application", "profil_olfactif"]


BRIEF_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {field: {"type": ["string", "null"]} for field in LLM_FIELDS},
    "required": LLM_FIELDS,
}

BRIEF_PROMPT = """Tu extrais deux informations du message d'un client B2B d'un fournisseur d'arômes et de fragrances :
- application : le produit fini dans lequel l'arôme ou la fragrance sera utilisé, avec son format s'il est donné.
- profil_olfactif : les goûts, notes ou odeurs recherchés.
Recopie les mots du client. Si une information n'est pas dans le message, mets null. N'invente rien.
Réponds uniquement avec l'objet JSON."""

VOLUME_RE = re.compile(r"\d[\d\s.,]*\s?(?:kg|kilos?|tonnes?|t\b|litres?|l\b)", re.IGNORECASE)
PRICE_RE = re.compile(r"\d[\d\s.,]*\s?(?:€|euros?)(?:\s?/\s?kg)?", re.IGNORECASE)
PLACEHOLDER_FOR = {"allergenes": "Aucune exclusion demandée", "contraintes": "Aucune contrainte particulière"}
PLACEHOLDERS = {"Non précisé", "Aucune exclusion demandée", "Aucune contrainte particulière"}
NEGATIVE_RE = re.compile(
    r"^(?:non(?: merci)?|aucun\w*|rien|ras|neant|néant|pas d.allerg\w*|pas de contraintes?)\W*$", re.IGNORECASE
)
# Allergènes de l'annexe II du Règlement (UE) 1169/2011, tels qu'un client les écrit
ALLERGEN_TERMS = {
    "lait": "lait", "lactose": "lait", "laitier": "lait", "gluten": "gluten", "ble": "gluten",
    "fruits a coque": "fruits à coque", "noix": "fruits à coque", "noisette": "fruits à coque",
    "amande": "fruits à coque", "arachide": "arachides", "cacahuete": "arachides", "soja": "soja",
    "oeuf": "œufs", "sesame": "sésame", "celeri": "céleri", "moutarde": "moutarde",
    "sulfite": "sulfites", "lupin": "lupin", "poisson": "poisson", "crustace": "crustacés",
    "mollusque": "mollusques",
}


def align_to_message(value: str, message: str) -> str:
    """Remplace les mots déformés par le LLM (« franche ») par ceux du client (« fraîche »)."""
    words = re.findall(r"[\w'’-]+", message)
    by_norm = {normalize(w): w for w in words}

    def fix(match: re.Match[str]) -> str:
        word = match.group(0)
        if len(word) < 4 or normalize(word) in by_norm:
            return word
        close = difflib.get_close_matches(normalize(word), by_norm, n=1, cutoff=0.75)
        return by_norm[close[0]] if close else word

    return re.sub(r"[\w'’-]+", fix, value)


def rule_based(message: str) -> dict[str, str]:
    found: dict[str, str] = {}
    norm = normalize(message)
    if m := VOLUME_RE.search(message):
        found["volume"] = m.group(0).strip()
    if m := PRICE_RE.search(message):
        found["prix_cible"] = m.group(0).strip()
    if re.search(r"sans allergen|aucun allergen|pas d.allergen", norm):
        found["allergenes"] = "Sans allergène à déclarer"
    elif re.search(r"\b(?:sans|pas de|pas d'|exclure|eviter|allergi\w*|intoleran\w*)\b", norm):
        named = sorted({label for word, label in ALLERGEN_TERMS.items() if re.search(rf"\b{word}", norm)})
        if named:
            found["allergenes"] = "Sans " + ", ".join(named)
    tags = [label for pattern, label in [
        (r"\bnaturel", "naturel"), (r"\bbio\b|biologique", "bio"), (r"vegan|vegetal", "végétal"),
        (r"sans sucre", "sans sucre"), (r"\buht\b", "UHT"), (r"pasteuris", "pasteurisation"),
        (r"halal", "halal"), (r"casher|kasher", "casher"),
    ] if re.search(pattern, norm)]
    if tags:
        found["contraintes"] = ", ".join(tags)
    return found


def update_brief(body: BriefRequest, llm: LLMClient) -> LiveBrief:
    brief = body.brief.model_dump()
    message = body.message.strip()
    is_first = all(v is None for v in brief.values())
    # Le front pose une question sur le premier champ vide : le message y répond
    answered = None if is_first else next((f for f in BRIEF_FIELDS if brief[f] is None), None)

    extracted = llm.chat_json(
        [{"role": "system", "content": BRIEF_PROMPT},
         {"role": "user", "content": f"Brief actuel : {brief}\nNouveau message du client : {message}"}],
        BRIEF_SCHEMA,
    ) or {}
    extracted = {k: align_to_message(v.strip(), message) for k, v in extracted.items()
                 if k in LLM_FIELDS and isinstance(v, str) and v.strip() and v.strip().lower() != "null"}
    rules = rule_based(message)

    for field, value in {**extracted, **rules}.items():
        current = brief[field]
        if current is None or current in PLACEHOLDERS:
            brief[field] = value
        elif field == "contraintes" and value not in current:
            brief[field] = f"{current}, {value}"

    if is_first and brief["application"] is None:
        brief["application"] = message
    if answered and brief[answered] is None:
        if NEGATIVE_RE.match(message):
            brief[answered] = PLACEHOLDER_FOR.get(answered, "Non précisé")
        elif not rules.keys() - {answered}:
            # Le client répond à la question posée… sauf s'il parle d'autre chose
            if answered not in ("volume", "prix_cible") or re.search(r"\d", message):
                brief[answered] = message
            elif brief["profil_olfactif"]:
                brief["profil_olfactif"] = f"{brief['profil_olfactif']}, {message}"
    return LiveBrief(**brief)
