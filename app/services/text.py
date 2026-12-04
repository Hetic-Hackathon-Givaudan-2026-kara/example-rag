"""Outils de texte partagés : normalisation, chiffres sourcés, citations littérales."""

import re
import unicodedata


def normalize(text: str) -> str:
    return unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode().lower()


NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def is_grounded(text: str, context: str) -> bool:
    """Garde-fou : chaque nombre cité par le LLM doit figurer dans les sources fournies."""
    known = {n.replace(",", ".") for n in NUMBER_RE.findall(context)}
    return all(n.replace(",", ".") in known for n in NUMBER_RE.findall(text))


def plain(text: str) -> str:
    """Minuscules sans accents, pour vérifier qu'une citation figure bien dans la demande."""
    folded = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).split())


WORD = re.compile(r"[\w'’-]+")


def same_word(a: str, b: str) -> bool:
    """Même mot, ou même radical (pétillant / pétillantes) à partir de 5 lettres."""
    return a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a)))


def literal_part(quote: str, text: str) -> str | None:
    """Plus long extrait de la demande, recopié tel quel, que la citation du modèle reprend.
    Le modèle reformule parfois sa citation : on ne garde que ce qui figure vraiment dans la demande.
    Une citation sans aucun mot (de 4 lettres ou plus) de la demande ne justifie rien."""
    words = [(m.start(), m.end(), plain(m.group())) for m in WORD.finditer(text)]
    cited = [plain(w) for w in WORD.findall(quote)]
    best: tuple[int, int, int] | None = None
    for i in range(len(words)):
        for j in range(len(cited)):
            n = 0
            while i + n < len(words) and j + n < len(cited) and same_word(words[i + n][2], cited[j + n]):
                n += 1
            if n and any(len(w[2]) >= 4 for w in words[i:i + n]):
                size = words[i + n - 1][1] - words[i][0]
                if best is None or size > best[0]:
                    best = (size, words[i][0], words[i + n - 1][1])
    return text[best[1]:best[2]] if best else None
