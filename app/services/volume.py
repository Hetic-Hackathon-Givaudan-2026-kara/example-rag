"""Extraction déterministe du volume demandé (nombre + unité), directement dans le texte du client."""

from __future__ import annotations

import re

_PATTERN = re.compile(
    r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(kilogrammes?|kilos?|kg|grammes?|g|tonnes?|t)\b",
    re.IGNORECASE,
)
_UNITES = {
    "kilogramme": "kg", "kilogrammes": "kg", "kilo": "kg", "kilos": "kg", "kg": "kg",
    "gramme": "g", "grammes": "g", "g": "g",
    "tonne": "t", "tonnes": "t", "t": "t",
}


def extraire_volume(texte: str) -> tuple[float, str] | None:
    """Retourne (valeur, unité) si le texte contient une quantité (ex. « 50 kg »), sinon None.

    La valeur provient du texte du client : elle respecte la règle de traçabilité.
    Seule la première quantité trouvée est retenue.
    """
    correspondance = _PATTERN.search(texte)
    if correspondance is None:
        return None
    valeur = float(correspondance.group(1).replace(",", "."))
    if valeur <= 0:
        return None
    return valeur, _UNITES[correspondance.group(2).lower()]
