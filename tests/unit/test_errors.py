"""Pannes d'Ollama et de PostgreSQL : codes HTTP attendus."""

import pytest
from fastapi.testclient import TestClient

from app.core.errors import DatabaseUnavailableError, LLMUnavailableError
from tests.conftest import FakeLLM, FakeRepository


def test_ollama_down_gives_502(client: TestClient, llm: FakeLLM, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(text: str) -> list[float]:
        raise LLMUnavailableError("Ollama injoignable")

    monkeypatch.setattr(llm, "embed_query", fail)
    assert client.post("/search", json={"question": "vanille"}).status_code == 502


def test_database_down_gives_503(client: TestClient, repo: FakeRepository, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail() -> dict[str, int]:
        raise DatabaseUnavailableError("PostgreSQL injoignable")

    monkeypatch.setattr(repo, "chunk_counts", fail)
    assert client.get("/health").status_code == 503
