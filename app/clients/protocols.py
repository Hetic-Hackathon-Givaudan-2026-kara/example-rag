"""Contrat du client de modèle, pour que les tests injectent un faux."""

from typing import Any, Protocol


class LLMClient(Protocol):
    model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> str: ...

    def chat_json(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any] | None: ...

    def chat_json_strict(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]: ...
