"""Réponse de GET /health."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    chunks: dict[str, int]
    llm_model: str
    embed_model: str
