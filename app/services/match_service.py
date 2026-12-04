"""Recommandation de références : pertinence, exclusions expliquées et conseil."""

import math
import re
from typing import Any

from app.clients.protocols import LLMClient
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.match import MatchRequest, MatchResponse, Recommendation
from app.services import faits
from app.services.brief_service import ALLERGEN_TERMS, BRIEF_FIELDS
from app.services.retrieval import run_search, to_source
from app.services.text import is_grounded, normalize

FRAGRANCE_WORDS = re.compile(
    r"\b(?:savons?|shampo\w*|gel douche|douche|lessives?|assouplissants?|parfums?|bougies?|"
    r"cremes? (?:pour|hydratante|corps|visage|mains)|cosmetiques?|deodorants?|ambiance|lingettes?|"
    r"eau de toilette|cologne|fragrances?)\b"
)
FLAVOR_WORDS = re.compile(
    r"\b(?:boissons?|aromes?|gouts?|saveurs?|alimentaires?|sirops?|sodas?|jus|the|cafe|lait\w*|"
    r"proteine\w*|yaourts?|dessert|smoothies?|limonades?)\b"
)
POWDER_WORDS = re.compile(r"poudre|diluer|reconstitu|melanger|sachet")
RTD_WORDS = re.compile(r"pret a boire|rtd|bouteille|canette|soda|jus|the glace|limonade|nectar|smoothie")

STOPWORDS = {"pour", "avec", "sans", "dans", "une", "des", "aux", "arome", "aromes", "produit",
             "cherche", "souhaite", "voudrais", "besoin", "plus", "tres", "bien", "possible",
             "boisson", "boissons", "fragrance", "fragrances", "note", "notes"}

FOLLOWUPS = {
    "application": "Dans quelle application ce profil sera-t-il utilisé ?",
    "profil_olfactif": "Quelles notes souhaitez-vous retrouver dans ce profil ?",
    "volume": "Quel volume prévisionnel souhaitez-vous pour ce lancement ?",
    "prix_cible": "Avez-vous un prix cible indicatif par kilogramme ?",
    "allergenes": "Y a-t-il des allergènes à exclure de la formule ?",
    "contraintes": "Avez-vous d'autres contraintes (naturel, certification ou procédé) ?",
}

MATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "justifications": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"ref_code": {"type": "string"}, "texte": {"type": "string"}},
                "required": ["ref_code", "texte"],
            },
        },
    },
    "required": ["justifications"],
}

MATCH_PROMPT = """Tu es un conseiller aromaticien B2B. On te donne le brief du client et des fiches produits.
Pour chaque fiche, écris une justification d'une phrase (25 mots maximum) qui explique en quoi ce produit
répond au brief. Commence directement par l'atout du produit ; ne répète ni son nom ni son code.
Ne décris que ce qui est écrit dans la fiche : si le produit ne correspond pas à une partie du brief,
n'affirme pas le contraire. En français. Réponds uniquement avec l'objet JSON."""


def ask(message: str) -> MatchResponse:
    """Question au client, sans proposition."""
    return MatchResponse(recommendations=[], assistantMessage=message, sources=[])




def parse_kg(text: str | None) -> float | None:
    """« 800 kg », « 1,5 tonne », « 2 t », « 500 litres » (densité ≈ 1) → kilogrammes."""
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|kilos?|tonnes?|t\b|litres?|l\b)?", normalize(text or ""))
    if not m:
        return None
    value = float(m.group(1).replace(",", "."))
    return value * 1000 if (m.group(2) or "").startswith("t") else value


def parse_price(text: str | None) -> float | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)", text or "")
    return float(m.group(1).replace(",", ".")) if m else None


def packaging_plan(meta: dict[str, Any], volume_kg: float | None) -> str:
    """Conditionnement proposé : le plus grand contenant de la fiche, en nombre d'unités."""
    sizes = sorted({int(n) for n in re.findall(r"(\d+) kg", meta.get("conditionnement", "").split(";")[0])})
    if not sizes:
        return str(meta.get("conditionnement", ""))
    container = "sacs" if "Sacs" in meta.get("conditionnement", "") else "bidons"
    if not volume_kg:
        return f"{container.capitalize()} de {' ou '.join(map(str, sizes))} kg"
    size = sizes[-1]
    return f"{math.ceil(volume_kg / size)} {container} de {size} kg"


def fallback_justification(meta: dict[str, Any]) -> str:
    profil = meta.get("profil_sensoriel") or meta.get("profil_olfactif") or ""
    applications = ", ".join(meta.get("applications_suggerees", [])[:2])
    return f"{profil} Adapté notamment aux {applications}." if applications else profil


def technical_advice(meta: dict[str, Any], needs_heat_stability: bool) -> str:
    """Conseil technique recopié de la fiche : jamais reformulé par le LLM, donc toujours exact."""
    parts = []
    if needs_heat_stability and meta.get("tenue_thermique"):
        parts.append(meta["tenue_thermique"])
    elif meta.get("points_attention") and meta.get("categorie") == "Flavor":
        parts.append(meta["points_attention"][0])
    parts.append(f"Dosage recommandé : {meta.get('dosage_recommande', 'voir la fiche').rstrip('.')}.")
    return " ".join(parts)


def exclusion_reason(meta: dict[str, Any], category: str, wants_natural: bool, wants_no_allergen: bool,
                     excluded_allergens: set[str]) -> str | None:
    """Raison pour laquelle une fiche ne respecte pas le brief, ou None si elle convient."""
    if wants_natural and not meta.get("naturel"):
        return "arôme de synthèse, non naturel" if category == "Flavor" else "composition non naturelle"
    declared = fiche_allergens(meta)
    if wants_no_allergen and declared:
        if category == "Fragrance":
            return "allergènes à déclarer : " + str(meta["allergenes"]).split(":", 1)[-1].strip(" .")
        return "allergène déclaré"
    conflict = next((a for a in excluded_allergens if a in declared), None)
    return f"contient : {conflict}" if conflict else None


def valid_justification(text: str | None, row: dict[str, Any], terms: set[str]) -> str | None:
    """Écarte les justifications vides, trop longues, qui citent un code produit, ou qui prêtent au
    produit une caractéristique du brief absente de sa fiche (ex. « agrumes » pour un cèdre)."""
    if not text or len(text) > 260 or re.search(r"(?:aroma|fragrance)-[a-z]+-\d{3}", text):
        return None
    fiche = normalize(row["content"])
    claimed = {stem(w) for w in re.findall(r"[a-z]{4,}", normalize(text))}
    if any(term in claimed and term not in fiche for term in terms):
        return None
    return text


def fiche_allergens(meta: dict[str, Any]) -> str:
    text = normalize(meta.get("allergenes", ""))
    return "" if text.startswith(("aucun", "sans allergene")) else text


# --- Pertinence : le profil demandé, avec le vocabulaire du métier --------------------

# Un mot du client élargi aux termes des fiches qui y répondent
SYNONYMS = {
    "gourmand": ["gourmand", "vanille", "caramel", "chocolat", "cacao", "noisette", "praline", "miel", "biscuit"],
    "agrumes": ["agrume", "citron", "orange", "bergamote", "pamplemousse", "yuzu", "mandarine", "hesperide"],
    "rouges": ["fruit rouge", "fraise", "framboise", "cassis", "cerise", "myrtille"],
    "exotique": ["tropical", "mangue", "passion", "ananas", "goyave", "litchi", "coco"],
    "tropical": ["tropical", "mangue", "passion", "ananas", "goyave", "litchi", "coco"],
    "fraiche": ["frais", "fraicheur", "hesperide", "aquatique", "marine", "agrume"],
    "frais": ["frais", "fraicheur", "hesperide", "aquatique", "marine", "agrume"],
    "fraicheur": ["frais", "fraicheur", "hesperide", "aquatique", "marine", "agrume"],
    "boise": ["bois", "cedre", "santal", "vetiver", "patchouli"],
    "floral": ["floral", "fleur", "rose", "jasmin", "pivoine", "neroli", "lavande"],
    "fleuri": ["floral", "fleur", "rose", "jasmin", "pivoine", "neroli", "lavande"],
    "propre": ["propre", "musc", "coton", "linge"],
    "peche": ["peche", "nectarine"],
    "chocolat": ["chocolat", "cacao"],
    "masque": ["masque", "masquant", "amertume", "carton", "attenue"],
    "masquer": ["masque", "masquant", "amertume", "carton", "attenue"],
}
PROFILE_STOPWORDS = {"gout", "gouts", "saveur", "odeur", "note", "notes", "profil", "plutot", "assez", "tres",
                     "avec", "pour", "sans", "dans", "aux", "des", "une", "qui", "que", "leger", "legere",
                     "arome", "aromes", "fragrance", "parfum", "type", "style", "naturel", "naturelle",
                     "fruit", "fruits"}


def stem(word: str) -> str:
    """Racine d'un mot (« vanillee » → « vanil ») ; une expression reste entière."""
    return word if " " in word or len(word) <= 5 else word[:5]


def profile_concepts(profile: str | None) -> list[list[str]]:
    """Chaque mot significatif du profil devient un concept : lui-même, ou ses synonymes métier."""
    concepts = []
    for word in re.findall(r"[a-z]{4,}", normalize(profile or "")):
        if word in PROFILE_STOPWORDS:
            continue
        key = next((k for k in SYNONYMS if stem(k) == stem(word)), None)
        concepts.append(SYNONYMS[key] if key else [word])
    return concepts


def descriptive_text(row: dict[str, Any]) -> str:
    meta = row["metadata"]
    return normalize(" ".join([
        row["section"], meta.get("famille", ""), meta.get("famille_olfactive", ""),
        meta.get("profil_sensoriel") or meta.get("profil_olfactif") or "",
        " ".join(meta.get("points_attention", [])), " ".join(meta.get("matieres_cles", [])),
    ]))


def concept_hits(concepts: list[list[str]], text: str) -> int:
    return sum(1 for terms in concepts if any(stem(t) in text for t in terms))


def match_brief(body: MatchRequest, repo: KnowledgeRepository, llm: LLMClient) -> MatchResponse:
    """Recommande jusqu'à trois références qui correspondent vraiment au brief."""
    """Recommande jusqu'à trois références qui correspondent vraiment au brief."""
    brief = body.brief
    if brief.a_clarifier:
        return ask(f"Votre demande contient deux exigences qui semblent incompatibles : {brief.a_clarifier}. "
                   "Laquelle est prioritaire pour vous ?")
    # Sans produit ni goût, une recommandation serait devinée : on demande d'abord
    missing = [f for f in ("application", "profil_olfactif") if getattr(brief, f) is None]
    if missing:
        return ask("Avant de vous proposer une référence, il me manque une information. "
                   + " ".join(FOLLOWUPS[f] for f in missing))
    context_text = " ".join(filter(None, [brief.application, brief.profil_olfactif, brief.contraintes]))
    norm = normalize(context_text)
    category = "Fragrance" if FRAGRANCE_WORDS.search(norm) and not FLAVOR_WORDS.search(norm) else "Flavor"
    wanted_format = ("Poudre à mélanger" if POWDER_WORDS.search(norm)
                     else "Prête à boire" if RTD_WORDS.search(norm) else None)
    wants_natural = "naturel" in normalize(brief.contraintes or "")
    needs_heat_stability = bool(re.search(r"\buht\b|sterilis|cuisson|hot fill", norm))
    allergen_brief = normalize(brief.allergenes or "")
    wants_no_allergen = "sans allergene" in allergen_brief
    excluded_allergens = set() if "aucun" in allergen_brief else {
        normalize(label) for word, label in ALLERGEN_TERMS.items() if re.search(rf"\b{word}", allergen_brief)
    }
    volume_kg = parse_kg(brief.volume)
    target_price = parse_price(brief.prix_cible)
    concepts = profile_concepts(brief.profil_olfactif)
    application_terms = {stem(w) for w in re.findall(r"[a-z]{4,}", normalize(brief.application or ""))
                         if w not in STOPWORDS}

    candidates = run_search(repo, llm, context_text, 30, doc_types=["fiche_produit"], category=category)
    guides = run_search(repo, llm, context_text, 2, doc_types=["guide", "reglementation"])
    catalog_ids = repo.catalog_ids([c["ref_code"] for c in candidates])

    # 1. Score de pertinence : sens (vecteurs) + profil + application + contraintes techniques
    scored = []
    for row in candidates:
        meta = row["metadata"]
        row["profile_hits"] = concept_hits(concepts, descriptive_text(row))
        applications = normalize(" ".join(meta.get("applications_suggerees", [])))
        app_hits = sum(1 for t in application_terms if t in applications)
        bonus = 0.07 * min(row["profile_hits"], 3) + 0.03 * min(app_hits, 2)
        if wanted_format and meta.get("format_application"):
            # Un arôme liquide ne convient pas à un mélange sec, et inversement
            bonus += 0.05 if meta["format_application"] == wanted_format else -0.06
        if needs_heat_stability:
            tenue = meta.get("tenue_thermique", "")
            bonus += 0.05 if tenue.startswith("Stable") else -0.05 if tenue.startswith("Fragile") else 0
        row["over_budget"] = bool(target_price and meta.get("prix_min_eur_kg", 0) > target_price)
        if row["over_budget"]:
            bonus -= 0.08
        row["relevance"] = round(max(min(row["score"] + bonus, 0.99), 0.0), 4)
        scored.append(row)
    scored.sort(key=lambda item: item["relevance"], reverse=True)

    # 2. Un masquant n'est pas un goût : il est conseillé en complément, pas classé parmi les arômes
    complement = next((r for r in scored if r["metadata"].get("famille") == "Masquant"
                       and re.search(r"masqu|amertume|proteine", norm)), None)
    scored = [r for r in scored if r["metadata"].get("famille") != "Masquant"]

    # 3. Hors profil : une référence qui ne partage aucun concept du profil demandé n'est pas proposée
    if concepts and any(r["profile_hits"] for r in scored):
        scored = [r for r in scored if r["profile_hits"]]

    # 4. Contraintes du client : on écarte, et on explique (parmi les pistes que le client aurait vues)
    top: list[dict[str, Any]] = []
    discarded: list[str] = []
    for position, row in enumerate(scored):
        if len(top) == 3 and position >= 5:
            break
        reason = exclusion_reason(row["metadata"], category, wants_natural, wants_no_allergen, excluded_allergens)
        if reason:
            discarded.append(f"{row['section']} ({reason})")
        elif len(top) < 3:
            top.append(row)

    fiches = "\n\n".join(f"[{r['ref_code']}]\n{r['content']}" for r in top)
    extraits = "\n\n".join(f"[{g['section']}]\n{g['content'][:900]}" for g in guides)
    generated = llm.chat_json(
        [{"role": "system", "content": MATCH_PROMPT},
         {"role": "user", "content": f"Brief : {brief.model_dump()}\n\nFiches :\n{fiches}"}],
        MATCH_SCHEMA,
    ) or {}
    sources_text = f"{fiches}\n{extraits}\n{brief.model_dump()}"
    justifications = {
        j.get("ref_code"): j.get("texte", "").strip()
        for j in generated.get("justifications", [])
        if isinstance(j, dict) and is_grounded(j.get("texte", ""), sources_text)
    }
    concept_stems = {stem(t) for terms in concepts for t in terms}

    recommendations = []
    for row in top:
        meta = row["metadata"]
        moq = faits.minimum_volume(meta)
        recommendations.append(Recommendation(
            id=row["ref_code"],
            name=row["section"],
            justification=valid_justification(justifications.get(row["ref_code"]), row, concept_stems)
            or fallback_justification(meta),
            price=f"{meta['prix_min_eur_kg']} à {meta['prix_max_eur_kg']}"
            if meta.get("prix_min_eur_kg")
            else "Sur devis",
            minimumVolume=str(moq) if moq else "Sur devis",
            score=row["relevance"],
            details=row["content"],
            catalogId=catalog_ids.get(row["ref_code"]),
            packaging=packaging_plan(meta, volume_kg),
            quantityKg=int(volume_kg) if volume_kg else moq,
            overBudget=row["over_budget"],
        ))

    next_field = next((f for f in BRIEF_FIELDS if getattr(brief, f) is None), None)
    if not recommendations:
        closing = ("Aucune référence ne respecte toutes vos contraintes. "
                   "Pouvez-vous assouplir l'une d'elles (naturel, allergènes, format) ?")
    elif next_field:
        closing = FOLLOWUPS[next_field]
    else:
        closing = ("Votre brief est complet. Demandez un échantillon de la référence qui vous intéresse : "
                   "vous pourrez ensuite la commander depuis « Mes demandes ».")

    parts = []
    if recommendations:
        best = recommendations[0]
        parts.append(f"Meilleure piste : {best.name} (réf. {best.id}). {best.justification}")
        if len(recommendations) > 1:
            others = " ; ".join(f"{r.name} ({short_reason(r, top[i + 1])})"
                                for i, r in enumerate(recommendations[1:]))
            parts.append(f"Autres options : {others}.")
        if concepts and len(recommendations) < 3:
            parts.append(f"Seules {len(recommendations)} référence(s) du catalogue correspondent vraiment "
                         f"à ce profil : je ne complète pas avec des références hors sujet.")
        parts.append(f"Conseil technique : {technical_advice(top[0]['metadata'], needs_heat_stability)}")
        if complement and not exclusion_reason(complement["metadata"], category, wants_natural,
                                               wants_no_allergen, excluded_allergens):
            parts.append(f"En complément : {complement['section']} (réf. {complement['ref_code']}), "
                         f"{complement['metadata']['profil_sensoriel'][0].lower()}"
                         f"{complement['metadata']['profil_sensoriel'][1:]}")
        if volume_kg or target_price:
            parts.append(order_summary(recommendations, top, volume_kg, target_price))
        respected = []
        if wants_natural:
            respected.append("naturel uniquement" if category == "Fragrance"
                             else "arômes naturels uniquement (mention UE « arôme naturel »)")
        if excluded_allergens:
            respected.append((brief.allergenes or "").strip().lower())
        if wants_no_allergen:
            respected.append("aucun allergène à déclarer")
        if respected:
            parts.append("Contraintes respectées par toutes les pistes : " + " ; ".join(respected) + ".")
    if wants_no_allergen and category == "Fragrance" and any("Limonène" in d for d in discarded):
        parts.append("À savoir : les huiles d'agrumes contiennent naturellement du limonène et du linalol, "
                     "allergènes à déclarer sur l'étiquette d'un cosmétique (Règlement (CE) 1223/2009). "
                     "Une note agrumes sans allergène à déclarer n'existe donc pas dans le catalogue : "
                     "voici les alternatives les plus proches.")
    if discarded:
        shown = " ; ".join(discarded[:3])
        more = f" et {len(discarded) - 3} autre(s)" if len(discarded) > 3 else ""
        parts.append(f"J'ai écarté : {shown}{more}.")
    parts.append(closing)
    message = "\n\n".join(parts)

    return MatchResponse(
        recommendations=recommendations,
        assistantMessage=message,
        sources=[to_source(r) for r in top + guides],
    )


def short_reason(rec: Recommendation, row: dict[str, Any]) -> str:
    """Ce qui distingue une option secondaire : format, naturalité, prix."""
    meta = row["metadata"]
    bits = [meta.get("format_application", "").lower() or meta.get("famille_olfactive", "").lower()]
    bits.append("naturel" if meta.get("naturel") else "synthèse, plus économique")
    bits.append(f"{rec.price} €/kg")
    return ", ".join(b for b in bits if b)


def order_summary(recs: list[Recommendation], rows: list[dict[str, Any]], volume_kg: float | None,
                  target_price: float | None) -> str:
    best, meta = recs[0], rows[0]["metadata"]
    lines = []
    if volume_kg:
        moq = faits.minimum_volume(meta)
        moq_txt = f" (minimum de commande {moq} kg respecté)" if moq and volume_kg >= moq else (
            f" (attention : en dessous du minimum de commande de {moq} kg)" if moq else "")
        lines.append(f"pour {int(volume_kg)} kg de {best.name}, prévoir {best.packaging}{moq_txt}")
    if target_price:
        within = [r.name for r in recs if not r.overBudget]
        above = [f"{r.name} ({r.price} €/kg)" for r in recs if r.overBudget]
        if within:
            lines.append(f"dans votre prix cible de {target_price:g} €/kg : {', '.join(within)}")
        if above:
            lines.append(f"au-dessus : {', '.join(above)}")
    return "Commande : " + " ; ".join(lines) + ". Prix indicatifs, confirmés sur devis."
