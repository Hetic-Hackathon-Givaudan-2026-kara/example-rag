"""Faux modèle et faux dépôt : les tests ne contactent ni Ollama ni PostgreSQL."""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_llm, get_repository
from app.core.config import ROOT_DIR, Settings, get_settings
from app.core.errors import ModelError
from app.main import create_app
from app.services.ingest_service import load_fiches

KEY = "cle-de-test"


class FakeLLM:
    model = "faux-modele"

    def __init__(self) -> None:
        self.text = "Réponse de test."
        # Réponse JSON : un dict fixe, ou une fonction du dernier message (plusieurs questions au modèle)
        self.json: dict[str, Any] | Callable[[str], dict[str, Any] | None] | None = None

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.0]

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> str:
        return self.text

    def chat_json(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any] | None:
        return self.json(messages[-1]["content"]) if callable(self.json) else self.json

    def chat_json_strict(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]:
        raw = self.chat_json(messages, schema)
        if raw is None:
            raise ModelError("faux modèle sans réponse")
        return raw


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

    def sheets(self, ref_codes: list[str]) -> list[dict[str, Any]]:
        return [{**f, "score": 1.0} for f in self.fiches if f["ref_code"] in ref_codes]

    def catalog_ids(self, ref_codes: list[str]) -> dict[str, int]:
        return {ref: index for index, ref in enumerate(ref_codes, start=1)}


@pytest.fixture(autouse=True)
def security_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Journal et liste d'approbation propres à chaque test (jamais ceux du dépôt)."""
    monkeypatch.setenv("SECURITY_LOG", str(tmp_path / "securite.jsonl"))
    monkeypatch.setenv("APPROVED_FILE", str(tmp_path / "sections_approuvees.json"))
    get_settings.cache_clear()
    yield tmp_path / "securite.jsonl"
    get_settings.cache_clear()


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
