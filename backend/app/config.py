"""Application configuration loaded from environment variables / backend/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime settings for the ResearchPilot backend.

    All values can be overridden with environment variables (or backend/.env).
    Defaults are safe: the app starts without any API keys and reports its
    configuration status through /api/health.
    """

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # LLM (Groq)
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    groq_max_retries: int = Field(default=1, ge=0, le=3)

    # Web search (Tavily)
    tavily_api_key: str | None = None
    max_search_results: int = Field(default=4, ge=1, le=5)

    # Persistence
    database_url: str = "sqlite:///./researchpilot.db"

    # CORS (comma-separated list is supported)
    frontend_origin: str = "http://localhost:5173"

    # Agent guard rails
    max_agent_iterations: int = Field(default=6, ge=1, le=12)
    max_request_bytes: int = Field(default=128_000, ge=1_000, le=1_000_000)

    log_level: str = "INFO"

    @field_validator("groq_api_key", "tavily_api_key", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("groq_model", mode="before")
    @classmethod
    def _clean_model(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("GROQ_MODEL must not be empty.")
            return cleaned
        return value

    @property
    def llm_configured(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def search_configured(self) -> bool:
        return bool(self.tavily_api_key)

    @property
    def agent_configured(self) -> bool:
        """The agent needs an LLM. Web search is optional for tool-free tasks."""
        return self.llm_configured

    @property
    def cors_origins(self) -> list[str]:
        origins = [origin.strip() for origin in self.frontend_origin.split(",") if origin.strip()]
        return origins or ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
