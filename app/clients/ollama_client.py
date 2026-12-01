"""Client Ollama : le seul module qui parle à Ollama (embeddings et génération)."""

import json
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import LLMUnavailableError


class OllamaClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.model = settings.llm_model

    def _post(self, path: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        if path == "/api/chat" and self.model.startswith("qwen3"):
            payload = {**payload, "think": False}  # qwen3 : pas de raisonnement affiché, plus rapide
        response = httpx.post(f"{self._settings.ollama_url}{path}", json=payload, timeout=timeout)
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        return data

    def _embed(self, texts: list[str], prefix: str) -> list[list[float]]:
        # nomic-embed-text distingue documents et requêtes par un préfixe
        if "nomic" not in self._settings.embed_model:
            prefix = ""
        try:
            data = self._post(
                "/api/embed",
                {"model": self._settings.embed_model, "input": [prefix + t for t in texts]},
                timeout=120,
            )
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Ollama injoignable ({self._settings.ollama_url}) : {exc}") from exc
        embeddings: list[list[float]] = data["embeddings"]
        return embeddings

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "search_document: ")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "search_query: ")[0]

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> str:
        try:
            data = self._post(
                "/api/chat",
                {"model": self.model, "messages": messages, "stream": False, "options": {"temperature": temperature}},
                timeout=self._settings.llm_timeout,
            )
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Erreur Ollama : {exc}") from exc
        return str(data["message"]["content"]).strip()

    def chat_json(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any] | None:
        """Réponse JSON contrainte par un schéma ; None si le modèle n'y arrive pas."""
        try:
            data = self._post(
                "/api/chat",
                {
                    "model": self.model,
                    "messages": messages,
                    "stream": False,
                    "format": schema,
                    "options": {"temperature": 0},
                },
                timeout=self._settings.llm_timeout,
            )
            parsed = json.loads(data["message"]["content"])
            return parsed if isinstance(parsed, dict) else None
        except (httpx.HTTPError, json.JSONDecodeError, KeyError):
            return None
