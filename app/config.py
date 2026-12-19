"""Application configuration and local .env management."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import dotenv_values, set_key

# Base directory is always the repository/portable root (parent of app/)
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = DATA_DIR / "docs"
UPLOADS_DIR = DATA_DIR / "uploads"
STATIC_DIR = BASE_DIR / "app" / "static"
DB_PATH = DATA_DIR / "gema.db"
ENV_PATH = BASE_DIR / ".env"

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-4-hydrogen")
DEFAULT_GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"

LEGACY_GEMINI_PREFIXES = ("gemini-1.5-", "gemini-2.0-", "gemini-2.5-")


def ensure_directories() -> None:
    """Ensure local runtime directories exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    STATIC_DIR.mkdir(parents=True, exist_ok=True)


class Settings:
    """Dynamic settings loaded from environment variables and local .env file."""

    def __init__(self) -> None:
        self.reload()

    def reload(self) -> None:
        env_values: dict[str, str | None] = {}
        if ENV_PATH.exists():
            env_values = dotenv_values(ENV_PATH)

        def _get(key: str, default: str = "") -> str:
            val = env_values.get(key)
            if val is not None and val.strip() != "":
                return val.strip()
            return os.environ.get(key, default).strip()

        self.gemini_api_key: str = _get("GEMINI_API_KEY", "")
        raw_gemini_model = _get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        if raw_gemini_model.startswith(LEGACY_GEMINI_PREFIXES):
            raw_gemini_model = DEFAULT_GEMINI_MODEL
        self.gemini_model: str = raw_gemini_model
        self.gemini_embedding_model: str = _get(
            "GEMINI_EMBEDDING_MODEL", DEFAULT_GEMINI_EMBEDDING_MODEL
        )
        self.groq_api_key: str = _get("GROQ_API_KEY", "")
        self.groq_model: str = _get("GROQ_MODEL", DEFAULT_GROQ_MODEL)
        self.host: str = _get("GEMA_HOST", "127.0.0.1")
        self.port: int = int(_get("GEMA_PORT", "8000") or "8000")

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def has_any_llm_key(self) -> bool:
        return self.has_gemini_key or self.has_groq_key

    def save_keys(
        self,
        gemini_api_key: str | None = None,
        groq_api_key: str | None = None,
    ) -> None:
        """Persist API keys strictly to local .env (never in SQLite or Git)."""
        if not ENV_PATH.exists():
            ENV_PATH.write_text(
                "# Local GEMA configuration (kept private on this PC)\n",
                encoding="utf-8",
            )
        if gemini_api_key is not None:
            cleaned = gemini_api_key.strip()
            set_key(str(ENV_PATH), "GEMINI_API_KEY", cleaned, quote_mode="never")
            os.environ["GEMINI_API_KEY"] = cleaned
        if groq_api_key is not None:
            cleaned = groq_api_key.strip()
            set_key(str(ENV_PATH), "GROQ_API_KEY", cleaned, quote_mode="never")
            os.environ["GROQ_API_KEY"] = cleaned
        self.reload()


settings = Settings()
