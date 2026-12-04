"""Charge le corpus de data/ dans PostgreSQL (pgvector).

    python -m scripts.ingest              # seules les sections validées sont indexées
    python -m scripts.ingest --approuver  # après relecture du corpus : valide les sections actuelles
"""

import sys

from app.api.deps import get_llm, get_repository
from app.core.config import get_settings
from app.services.ingest_service import ingest, load_corpus, screen


def main() -> None:
    settings = get_settings()
    llm = get_llm()
    chunks = load_corpus(settings.data_dir, settings.chunk_size)
    approve = "--approuver" in sys.argv
    if approve:
        print(f"{len(chunks)} sections approuvées dans {settings.approved_file.name}")
    chunks, report = screen(chunks, llm, approve)
    for line in report:
        print(line)
    print(f"{len(chunks)} passages à indexer avec '{settings.embed_model}'…")
    counts = ingest(chunks, get_repository(), llm)
    print("OK :", ", ".join(f"{doc_type} = {n}" for doc_type, n in sorted(counts.items())))


if __name__ == "__main__":
    main()
