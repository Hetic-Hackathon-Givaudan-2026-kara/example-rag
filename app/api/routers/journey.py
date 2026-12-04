"""Routes du parcours client : critères et proximité sémantique."""

from typing import Annotated

from fastapi import APIRouter, Body

from app.api import examples
from app.api.deps import LLM, Auth, Repository
from app.schemas.journey import CriteriaRequest, CriteriaResponse, SimilarityRequest
from app.services.criteria_service import read_criteria
from app.services.retrieval import similarity_scores

router = APIRouter(tags=["parcours"], dependencies=[Auth])


@router.post("/criteria")
def criteria(
    body: Annotated[CriteriaRequest, Body(openapi_examples=examples.CRITERIA)], repo: Repository, llm: LLM
) -> CriteriaResponse:
    """Qwen lit la demande libre ; la famille qu'il propose n'est retenue que si la recherche
    vectorielle la confirme (les fiches les plus proches de la demande sont de cette famille)."""
    return read_criteria(body, repo, llm)


@router.post("/similarity")
def similarity(
    body: Annotated[SimilarityRequest, Body(openapi_examples=examples.SIMILARITY)], repo: Repository, llm: LLM
) -> dict[str, float]:
    """Proximité sémantique (cosinus, 1 = identique) entre la demande et chaque fiche (RAG pgvector)."""
    return similarity_scores(repo, llm, body.text, body.codes)
