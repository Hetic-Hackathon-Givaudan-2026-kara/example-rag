"""État du service : contenu de la base et modèles configurés."""

from app.core.config import Settings
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.health import HealthResponse


def health_report(repo: KnowledgeRepository, settings: Settings) -> HealthResponse:
    return HealthResponse(
        status="ok",
        chunks=repo.chunk_counts(),
        llm_model=settings.llm_model,
        embed_model=settings.embed_model,
    )
