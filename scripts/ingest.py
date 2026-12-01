"""Charge le corpus de data/ dans PostgreSQL (pgvector). Usage : python -m scripts.ingest"""

from app.api.deps import get_llm, get_repository
from app.core.config import get_settings
from app.services.ingest_service import ingest, load_corpus


def main() -> None:
    settings = get_settings()
    chunks = load_corpus(settings.data_dir, settings.chunk_size)
    print(f"{len(chunks)} passages à indexer avec '{settings.embed_model}'…")
    counts = ingest(chunks, get_repository(), get_llm())
    print("OK :", ", ".join(f"{doc_type} = {n}" for doc_type, n in sorted(counts.items())))


if __name__ == "__main__":
    main()
