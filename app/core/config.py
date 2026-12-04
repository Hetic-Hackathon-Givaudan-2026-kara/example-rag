"""Configuration du service IA, lue depuis les variables d'environnement et le fichier .env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Clé attendue dans l'en-tête x-api-key (toutes les routes sauf /health)
    api_key: str = ""

    database_url: str = "postgresql://app:app@localhost:5432/app"

    # --- Modèles ---
    ollama_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:3b"
    embed_model: str = "nomic-embed-text"
    llm_timeout: float = 90

    # --- Découpage et recherche ---
    data_dir: Path = ROOT_DIR / "data"
    chunk_size: int = 1200  # en caractères
    top_k: int = 4

    # --- Garde-fous ---
    # Sections relues et validées : seules elles entrent dans l'index
    approved_file: Path = ROOT_DIR / "data" / "sections_approuvees.json"
    # « non » : sans liste d'approbation, la détection décide seule (mesures uniquement)
    approbation: str = "oui"
    # Journal des blocages (jamais le contenu écarté)
    security_log: Path = ROOT_DIR / "logs" / "securite.jsonl"

    # --- API ---
    # Adresses autorisées, séparées par des virgules
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
