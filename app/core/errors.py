"""Erreurs partagées par toutes les couches, traduites en codes HTTP dans app/main.py."""


class LLMUnavailableError(RuntimeError):
    """Ollama ne répond pas (éteint, délai dépassé, modèle absent) : HTTP 502."""


class DatabaseUnavailableError(RuntimeError):
    """PostgreSQL est injoignable ou la base n'est pas remplie : HTTP 503."""


class ModelError(RuntimeError):
    """Le modèle est injoignable ou sa réponse est inexploitable, là où il est indispensable : HTTP 503."""
