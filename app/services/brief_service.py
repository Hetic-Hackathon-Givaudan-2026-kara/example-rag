"""Mise à jour du brief : le modèle lit le produit et le goût, des règles lisent le reste, et les
exigences contradictoires sont signalées avant toute recommandation."""

import re

from app.clients.protocols import LLMClient
from app.schemas.brief import BriefRequest, LiveBrief
from app.services import analyse, guard
from app.services.text import normalize

BRIEF_FIELDS = ["application", "profil_olfactif", "volume", "prix_cible", "allergenes", "contraintes"]

# Complément du modèle : produits et goûts reconnus à coup sûr
APPLICATION_RE = (
    r"\b(?:boissons? (?:proteinees?|lactees?|energisantes?|vegetales?)(?: en poudre)?|the glace(?: pret a boire)?|"
    r"yaourts?(?: brasses?| a boire)?|smoothies?|limonades?|sirops?|sodas?|biscuits?|desserts?|bonbons?|shakes?|"
    r"savons?|shampo\w+|gels? douche|lessives?|bougies?|boissons?)\b"
)
TASTES = ("vanille", "peche", "fraise", "framboise", "citron", "orange", "mangue", "noisette", "chocolat",
          "caramel", "cafe", "menthe", "pomme", "cerise", "cassis", "ananas", "passion", "coco", "bergamote",
          "pamplemousse", "mandarine", "yuzu", "litchi", "abricot", "banane", "cannelle", "lavande", "rose",
          "jasmin", "agrumes", "fruits rouges", "exotique", "gourmand", "boise", "floral")
VAGUE_RE = re.compile(r"^(?:(?:un|une|mon|ma|notre|le|la|nouvel\w*|nouveau|bon\w*|sympa\w*|original\w*|"
                      r"quelque|chose|produit\w*|gamme|projet|arome\w*|parfum\w*|de|pour)\b\W*)+$")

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


def literal_slice(pattern: str, message: str) -> str | None:
    """Mots du client (avec leurs accents) correspondant à un motif cherché sans accents."""
    folded = "".join((normalize(c) or " ")[0] for c in message)
    m = re.search(pattern, folded)
    return message[m.start():m.end()] if m else None


def read_need(message: str, llm: LLMClient) -> dict[str, str]:
    """Produit et goût : le modèle lit, les listes connues complètent ce qu'il a manqué."""
    found = {k: v for k, v in analyse.need(message, llm).items() if not VAGUE_RE.match(normalize(v))}
    if "application" not in found and (value := literal_slice(APPLICATION_RE, message)):
        found["application"] = value
    profile = normalize(found.get("profil_olfactif", ""))
    missed = [t for taste in TASTES
              if (t := literal_slice(rf"\b{taste}\b", message)) and normalize(t) not in profile]
    if missed:
        found["profil_olfactif"] = ", ".join(filter(None, [found.get("profil_olfactif"), *missed]))
    return found


def find_conflict(message: str, llm: LLMClient) -> str | None:
    """Les deux exigences opposées du message, ou None."""
    norm = normalize(message)
    if re.search(r"\bnaturel", norm) and re.search(r"\b(?:de synthese|synthetique|artificiel)", norm) \
            and not re.search(r"naturel\w* ou |(?:synthese|synthetique|artificiel\w*) ou ", norm):
        return "« naturel » et « de synthèse »"
    if pair := analyse.conflict(message, llm):
        return f"« {pair[0]} » et « {pair[1]} »"
    return None


def update_brief(body: BriefRequest, llm: LLMClient) -> LiveBrief:
    brief = body.brief.model_dump()
    message = body.message.strip()
    clarifying = brief.pop("a_clarifier")
    is_first = all(v is None for v in brief.values())
    # Le front pose une question sur le premier champ vide : le message y répond
    answered = None if is_first or clarifying else next((f for f in BRIEF_FIELDS if brief[f] is None), None)

    rules = rule_based(message)
    # La réponse à une contradiction la tranche : si le client choisit la synthèse, « naturel » est retiré
    if clarifying and re.search(r"synthese|synthetique|artificiel|prix|moins cher", normalize(message)):
        rules.pop("contraintes", None)
        tags = [t for t in (brief["contraintes"] or "").split(", ") if t and t != "naturel"]
        brief["contraintes"] = ", ".join(tags) or None

    for field, value in {**read_need(message, llm), **rules}.items():
        current = brief[field]
        if current is None or current in PLACEHOLDERS:
            brief[field] = value
        elif field == "contraintes" and value not in current:
            brief[field] = f"{current}, {value}"

    if answered and brief[answered] is None:
        if NEGATIVE_RE.match(message):
            brief[answered] = PLACEHOLDER_FOR.get(answered, "Non précisé")
        elif not rules.keys() - {answered} and not VAGUE_RE.match(normalize(message)):
            # Le client répond à la question posée… sauf s'il parle d'autre chose
            if answered not in ("volume", "prix_cible") or re.search(r"\d", message):
                brief[answered] = message
            elif brief["profil_olfactif"]:
                brief["profil_olfactif"] = f"{brief['profil_olfactif']}, {message}"
    brief["a_clarifier"] = None if clarifying else find_conflict(message, llm)
    if brief["a_clarifier"]:
        guard.log_event("demande", "contradiction", f"demande : {message}")
    return LiveBrief(**brief)
