"""Routes de l'interface Nota : Qwen comprend la demande et rédige ; il ne calcule rien."""

from typing import Annotated, Any

from fastapi import APIRouter, Body

from app.api import examples
from app.api.deps import LLM, Auth
from app.schemas.nota import (
    SuggestRequest,
    SuggestResponse,
    SynthesisRequest,
    SynthesisResponse,
    UnderstandRequest,
    UnderstandResponse,
)
from app.services import nota_service

router = APIRouter(prefix="/nota", tags=["nota"], dependencies=[Auth])
UNAVAILABLE: dict[int | str, dict[str, Any]] = {503: {"description": "Modèle indisponible ou réponse inexploitable"}}


@router.post("/understand", responses=UNAVAILABLE)
def understand(
    body: Annotated[UnderstandRequest, Body(openapi_examples=examples.UNDERSTAND)], llm: LLM
) -> UnderstandResponse:
    """Transforme la demande libre en critères du moteur, chacun justifié par une citation du texte."""
    return nota_service.understand(body, llm)


@router.post("/suggest", responses=UNAVAILABLE)
def suggest(
    body: Annotated[SuggestRequest, Body(openapi_examples=examples.SUGGEST)], llm: LLM
) -> SuggestResponse:
    """Rapproche une saisie libre (« Autre… ») de l'option la plus proche, sans en inventer."""
    return nota_service.suggest(body, llm)


@router.post("/synthesis", responses=UNAVAILABLE)
def synthesis(
    body: Annotated[SynthesisRequest, Body(openapi_examples=examples.SYNTHESIS)], llm: LLM
) -> SynthesisResponse:
    """Rédige, pour l'expert, la synthèse d'une demande que le catalogue ne couvre pas."""
    return nota_service.synthesis(body, llm)
