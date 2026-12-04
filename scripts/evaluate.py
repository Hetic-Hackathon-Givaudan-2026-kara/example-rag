"""Évalue le RAG sur data/evaluation.jsonl.

- Recherche : la bonne source est-elle dans les passages retrouvés ? (sans LLM, rapide)
- Réponses (--answers) : part des éléments attendus présents dans la réponse du LLM.

Usage :
    python -m scripts.evaluate             # recherche seulement
    python -m scripts.evaluate --answers   # recherche + réponses du LLM (plus long)
"""

import argparse
import json
import time
import unicodedata
from typing import Any

from app.api.deps import get_llm, get_repository
from app.core.config import get_settings
from app.schemas.rag import Question
from app.services.answer_service import answer_question
from app.services.retrieval import run_search


def norm(text: str) -> str:
    return unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode().lower()


def matches(row: dict[str, Any], expected: str) -> bool:
    if "#" in expected:
        source, section = expected.split("#", 1)
        return row["source"] == source and norm(row["section"]) == norm(section)
    return row["ref_code"] == expected


def main_eval() -> None:
    settings = get_settings()
    repo, llm = get_repository(), get_llm()
    parser = argparse.ArgumentParser()
    parser.add_argument("--answers", action="store_true", help="appelle aussi le LLM")
    parser.add_argument("--top-k", type=int, default=settings.top_k)
    args = parser.parse_args()

    text = (settings.data_dir / "evaluation.jsonl").read_text(encoding="utf-8")
    cases = [json.loads(line) for line in text.splitlines()]
    hits = scored = 0
    coverage_total = 0.0
    for case in cases:
        rows = run_search(repo, llm, case["question"], args.top_k)
        expected = case["sources_attendues"]
        hit = any(matches(r, e) for r in rows for e in expected) if expected else None
        if hit is not None:
            scored += 1
            hits += int(hit)
        line = f"{case['id']} {'✔' if hit else '✘' if hit is False else '–'} recherche"

        if args.answers:
            start = time.time()
            answer = answer_question(Question(question=case["question"], top_k=args.top_k), repo, llm).answer
            elements = [e for e in case["elements_attendus"] if " ou " not in e]
            found = [e for e in elements if norm(e) in norm(answer)]
            coverage = len(found) / len(elements) if elements else 1.0
            coverage_total += coverage
            line += f" | réponse {coverage:.0%} ({time.time() - start:.1f} s)"
        print(f"{line} | {case['question']}")
        if args.answers:
            print(f"     → {answer[:220]}")

    print(f"\nRecherche : {hits}/{scored} questions avec la bonne source dans le top {args.top_k} "
          f"({hits / scored:.0%})")
    if args.answers:
        print(f"Réponses : {coverage_total / len(cases):.0%} des éléments attendus retrouvés "
              f"(modèle {settings.llm_model}, contrôle par mots-clés : à compléter par une lecture humaine)")


if __name__ == "__main__":
    main_eval()
