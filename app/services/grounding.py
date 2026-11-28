"""Contrôle de traçabilité : une valeur extraite doit avoir une trace dans le texte du client.

Un petit modèle remplit parfois des champs que le client n'a pas dits (il déduit un format, ou recopie un exemple
du prompt). Ce contrôle, fait par le code, écarte ces valeurs : mieux vaut une question de plus qu'un champ inventé.
"""

import re
import unicodedata

from app.schemas.brief import BriefExtraction, Format, Volume

POWDER_WORDS = ("poudre",)
LIQUID_WORDS = ("pret a boire", "liquide")
ARTIFICIAL_WORDS = ("artificiel", "synthetique")
FIELDS = ("application", "format", "profil_olfactif", "naturel", "volume", "contraintes")


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _traceable(value: str, haystack: str) -> bool:
    words = [word for word in re.findall(r"[a-z0-9]+", _norm(value)) if len(word) >= 4]
    if not words:
        short = _norm(value).strip()
        return short != "" and short in haystack
    # On compare les 5 premières lettres : « fruit » retrouve « fruits »
    return all(word[:5] in haystack for word in words)


def _keep_items(items: list[str] | None, haystack: str) -> list[str] | None:
    kept = [item for item in items or [] if _traceable(item, haystack)]
    return kept or None


def _format_is_traceable(value: Format, haystack: str) -> bool:
    words = POWDER_WORDS if value == Format.POUDRE else LIQUID_WORDS
    return any(word in haystack for word in words)


def _volume_is_traceable(volume: Volume, haystack: str) -> bool:
    number = f"{volume.valeur:g}"
    return number in haystack or number.replace(".", ",") in haystack


def _is_given(value: object) -> bool:
    return value is not None and value != [] and value != ""


def ground_extraction(extraction: BriefExtraction, text: str) -> tuple[BriefExtraction, list[str]]:
    """Renvoie l'extraction nettoyée et la liste des champs écartés."""
    haystack = _norm(text)

    application = extraction.application or None
    if application and not _traceable(application, haystack):
        application = None

    fmt = extraction.format
    if fmt is not None and not _format_is_traceable(fmt, haystack):
        fmt = None

    naturel = extraction.naturel
    if naturel is True and "naturel" not in haystack:
        naturel = None
    if naturel is False and not any(word in haystack for word in ARTIFICIAL_WORDS):
        naturel = None

    volume = extraction.volume
    if volume is not None and not _volume_is_traceable(volume, haystack):
        volume = None

    grounded = BriefExtraction(
        metier=extraction.metier,
        application=application,
        format=fmt,
        profil_olfactif=_keep_items(extraction.profil_olfactif, haystack),
        naturel=naturel,
        volume=volume,
        contraintes=_keep_items(extraction.contraintes, haystack),
    )
    dropped: list[str] = []
    for name in FIELDS:
        before = getattr(extraction, name)
        before = before if _is_given(before) else None
        if before != getattr(grounded, name):
            dropped.append(name)
    return grounded, dropped
