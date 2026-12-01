"""Faux modèle et faux dépôt : les tests ne contactent ni Ollama ni PostgreSQL."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_llm, get_repository
from app.core.config import ROOT_DIR, Settings, get_settings
from app.main import create_app
from app.services.ingest_service import load_fiches

KEY = "cle-de-test"


class FakeLLM:
    model = "faux-modele"

    def __init__(self) -> None:
        self.text = "Réponse de test."
        self.json: dict[str, Any] | None = None

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.0]

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> str:
        return self.text

    def chat_json(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any] | None:
        return self.json


class FakeRepository:
    """Renvoie les vraies fiches de data/, avec un score fixe."""

    def __init__(self) -> None:
        self.score = 0.8
        self.fiches = load_fiches(ROOT_DIR / "data")

    def chunk_counts(self) -> dict[str, int]:
        return {"fiche_produit": len(self.fiches)}

    def search(
        self,
        embedding: list[float],
        top_k: int,
        doc_types: list[str] | None = None,
        category: str | None = None,
        ref_codes: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        if doc_types and "fiche_produit" not in doc_types:
            return []
        rows = [
            {**f, "score": self.score}
            for f in self.fiches
            if (category is None or f["metadata"]["categorie"] == category)
            and (ref_codes is None or f["ref_code"] in ref_codes)
        ]
        return rows[:top_k]

    def product_names(self) -> list[tuple[str, str]]:
        return [(f["section"], f["ref_code"]) for f in self.fiches]

    def catalog_ids(self, ref_codes: list[str]) -> dict[str, int]:
        return {ref: index for index, ref in enumerate(ref_codes, start=1)}


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def repo() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def client(llm: FakeLLM, repo: FakeRepository) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, api_key=KEY)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_llm] = lambda: llm
    app.dependency_overrides[get_repository] = lambda: repo
    with TestClient(app, headers={"x-api-key": KEY}) as test_client:
        yield test_client
