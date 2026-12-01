"""Famille de goût d'une fiche d'arôme."""

import re
from typing import Any

from app.services.text import normalize

# Mots-clés par famille, comme dans api/src/assistant.ts (texte sans accents)
FAMILIES: dict[str, list[str]] = {
    "fruits rouges": ["fruits rouges", "fruit rouge", "fraise", "framboise", "cerise", "cassis",
                      "groseille", "myrtille", "mure"],
    "agrumes": ["agrume", "citron", "orange", "pamplemousse", "yuzu", "mandarine", "lime", "bergamote"],
    "vanille": ["vanille"],
    "chocolat": ["chocolat", "cacao"],
    "café": ["cafe", "espresso", "moka"],
    "fruits tropicaux": ["tropical", "exotique", "mangue", "passion", "ananas", "coco", "litchi",
                         "goyave", "banane"],
    "fruits à noyau": ["peche", "abricot", "prune", "nectarine"],
    "menthe": ["menthe"],
    "caramel": ["caramel"],
    "pomme et poire": ["pomme", "poire"],
    "herbes": ["basilic", "herbe", "verveine", "botanique"],
    "fruits secs": ["noisette", "amande", "praline"],
    "floral": ["floral", "fleur", "jasmin", "lavande", "sureau"],
    "épices": ["epice", "cannelle", "gingembre", "cardamome", "safran"],
    "thé": ["the vert", "the noir", "earl grey", "sencha", "matcha"],
    "miel": ["miel"],
    "melon": ["melon"],
}


def has_word(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}(s|e|es|x)?\b", text) is not None


def family_for(fiche: dict[str, Any]) -> str | None:
    """Famille du parcours client ; None pour ce qui n'est pas un goût (masquant)."""
    name = normalize(fiche["nom"])
    fam = fiche["famille"]
    by_family = {"Agrume": "agrumes", "Fruit rouge": "fruits rouges", "Fruit tropical": "fruits tropicaux",
                 "Fruit à noyau": "fruits à noyau", "Fruit à pépins": "pomme et poire",
                 "Fruit d'été": "melon", "Thé": "thé", "Floral": "floral"}
    if fam in by_family:
        return by_family[fam]
    if fam == "Masquant":
        return None
    for family in ["vanille", "chocolat", "caramel", "café", "miel", "fruits secs", "menthe"]:
        if any(has_word(name, w) for w in FAMILIES[family]):
            return family
    return "herbes" if fam == "Herbacé" else "épices"
