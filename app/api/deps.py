"""Assemblage des dépendances : le seul endroit qui construit les clients, et contrôle de la clé."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader

from app.clients.ollama_client import OllamaClient
from app.clients.protocols import LLMClient
from app.core.config import Settings, get_settings
from app.repositories.knowledge_repository import KnowledgeRepository

# Déclarée comme schéma de sécurité : le Swagger propose un bouton « Authorize »
api_key_header = APIKeyHeader(name="x-api-key", auto_error=False)


def check_key(
    settings: Annotated[Settings, Depends(get_settings)],
    key: Annotated[str | None, Depends(api_key_header)],
) -> None:
    if not settings.api_key or key != settings.api_key:
        raise HTTPException(401, "Clé d'API invalide")


@lru_cache
def get_llm() -> LLMClient:
    return OllamaClient(get_settings())


@lru_cache
def get_repository() -> KnowledgeRepository:
    settings = get_settings()
    return KnowledgeRepository(settings.database_url, settings.embed_model)


LLM = Annotated[LLMClient, Depends(get_llm)]
Repository = Annotated[KnowledgeRepository, Depends(get_repository)]
Auth = Depends(check_key)
