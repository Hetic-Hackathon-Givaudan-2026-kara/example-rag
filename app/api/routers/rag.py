"""Routes du RAG : passages retrouvés et réponses rédigées."""

from typing import Annotated

from fastapi import APIRouter, Body

from app.api import examples
from app.api.deps import LLM, Auth, Repository
from app.schemas.rag import Answer, Passage, Question
from app.services.answer_service import answer_question
from app.services.retrieval import search_passages

router = APIRouter(tags=["RAG"], dependencies=[Auth])


@router.post("/search")
def search(body: Question, repo: Repository, llm: LLM) -> list[Passage]:
    """Passages retrouvés seulement (sans LLM), pour déboguer la recherche."""
    return search_passages(repo, llm, body.question, body.top_k)


@router.post("/answer")
def answer(
    body: Annotated[Question, Body(openapi_examples=examples.QUESTION)], repo: Repository, llm: LLM
) -> Answer:
    """Répond à une question à partir des passages retrouvés."""
    return answer_question(body, repo, llm)
