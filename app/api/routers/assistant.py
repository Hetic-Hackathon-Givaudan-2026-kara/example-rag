"""Routes de l'assistant : mise à jour du brief et recommandations."""

from typing import Annotated

from fastapi import APIRouter, Body

from app.api import examples
from app.api.deps import LLM, Auth, Repository
from app.schemas.brief import BriefRequest, LiveBrief
from app.schemas.match import MatchRequest, MatchResponse
from app.services.brief_service import update_brief
from app.services.match_service import match_brief

router = APIRouter(tags=["assistant"], dependencies=[Auth])


@router.post("/brief")
def brief(body: Annotated[BriefRequest, Body(openapi_examples=examples.BRIEF)], llm: LLM) -> LiveBrief:
    """Met à jour le brief à partir du nouveau message du client."""
    return update_brief(body, llm)


@router.post("/match")
def match(
    body: Annotated[MatchRequest, Body(openapi_examples=examples.MATCH)], repo: Repository, llm: LLM
) -> MatchResponse:
    """Recommande jusqu'à trois références qui correspondent vraiment au brief."""
    return match_brief(body, repo, llm)
