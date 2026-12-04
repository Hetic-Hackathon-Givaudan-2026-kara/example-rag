"""Point d'entrée du service IA : `uvicorn app.main:app`."""

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routers import assistant, health, journey, nota, rag, security
from app.core.config import Settings, get_settings
from app.core.errors import DatabaseUnavailableError, LLMUnavailableError, ModelError

logger = logging.getLogger("uvicorn.error")


def _error(status: int, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": str(exc)})


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    if not resolved.api_key:
        logger.warning("API_KEY absente : les routes protégées répondront 401 (voir .env.example)")

    app = FastAPI(
        title="SmartOrder — IA Data",
        description="Recherche sémantique (pgvector) et réponses générées par un LLM Ollama "
        "à partir du corpus simulé de data/ (sources : data/SOURCES.md).",
        version="1.0.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(LLMUnavailableError)
    def llm_unavailable(_: Request, exc: LLMUnavailableError) -> JSONResponse:
        return _error(502, exc)

    @app.exception_handler(ModelError)
    def model_error(_: Request, exc: ModelError) -> JSONResponse:
        return _error(503, exc)

    @app.exception_handler(DatabaseUnavailableError)
    def database_unavailable(_: Request, exc: DatabaseUnavailableError) -> JSONResponse:
        return _error(503, exc)

    for router in (health.router, rag.router, security.router, assistant.router, journey.router, nota.router):
        app.include_router(router)
    return app


app = create_app()
