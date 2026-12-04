"""Outils de texte partagés."""

import re
import unicodedata


def normalize(text: str) -> str:
    return unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode().lower()


NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def is_grounded(text: str, context: str) -> bool:
    """Garde-fou : chaque nombre cité par le LLM doit figurer dans les sources fournies."""
    known = {n.replace(",", ".") for n in NUMBER_RE.findall(context)}
    return all(n.replace(",", ".") in known for n in NUMBER_RE.findall(text))
