"""Recherche sémantique : vectorise la requête (Ollama) puis interroge pgvector."""

from typing import Any

from app.clients.protocols import LLMClient
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.rag import Passage, Source


def run_search(
    repo: KnowledgeRepository,
    llm: LLMClient,
    query: str,
    top_k: int,
    doc_types: list[str] | None = None,
    category: str | None = None,
    ref_codes: list[str] | None = None,
) -> list[dict[str, Any]]:
    return repo.search(llm.embed_query(query), top_k, doc_types=doc_types, category=category, ref_codes=ref_codes)


def to_source(row: dict[str, Any]) -> Source:
    return Source(id=row["id"], section=row["section"], source=row["source"], score=row["score"])


def search_passages(repo: KnowledgeRepository, llm: LLMClient, question: str, top_k: int) -> list[Passage]:
    return [
        Passage(**to_source(r).model_dump(), doc_type=r["doc_type"], ref_code=r["ref_code"], content=r["content"])
        for r in run_search(repo, llm, question, top_k)
    ]


def similarity_scores(repo: KnowledgeRepository, llm: LLMClient, text: str, codes: list[str]) -> dict[str, float]:
    if not codes:
        return {}
    rows = run_search(repo, llm, text, len(codes), doc_types=["fiche_produit"], ref_codes=codes)
    return {r["ref_code"]: r["score"] for r in rows}
