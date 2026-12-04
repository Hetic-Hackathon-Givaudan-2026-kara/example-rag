"""Route de santé (sans clé)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Repository
from app.core.config import Settings, get_settings
from app.schemas.health import HealthResponse
from app.services.health_service import health_report

router = APIRouter(tags=["système"])


@router.get("/health")
def health(repo: Repository, settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """État de la base de connaissances et modèles utilisés (sans clé)."""
    return health_report(repo, settings)
