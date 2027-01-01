"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

PROVIDER_DEFAULT_URLS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "openai": "https://api.openai.com/v1",
}


@dataclass(frozen=True)
class Settings:
    """Runtime settings for Autonomous BI Guardrail."""

    llm_provider: str = field(
        default_factory=lambda: os.getenv("LLM_PROVIDER", "openrouter").lower()
    )
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", ""))
    llm_base_url: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", ""))
    analyst_model: str = field(
        default_factory=lambda: os.getenv("ANALYST_MODEL", "google/gemini-2.5-flash")
    )
    critic_model: str = field(
        default_factory=lambda: os.getenv("CRITIC_MODEL", "google/gemini-2.5-flash")
    )
    baseline_model: str = field(
        default_factory=lambda: os.getenv("BASELINE_MODEL", "google/gemini-2.5-flash")
    )
    sandbox_timeout_seconds: int = field(
        default_factory=lambda: int(os.getenv("SANDBOX_TIMEOUT_SECONDS", "5"))
    )
    max_execution_retries: int = field(
        default_factory=lambda: int(os.getenv("MAX_EXECUTION_RETRIES", "2"))
    )
    max_critic_retries: int = field(
        default_factory=lambda: int(os.getenv("MAX_CRITIC_RETRIES", "3"))
    )
    max_upload_mb: int = field(
        default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "100"))
    )
    cors_origins: list[str] = field(
        default_factory=lambda: [
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
            if origin.strip()
        ]
    )
    base_dir: Path = BASE_DIR
    datasets_dir: Path = BASE_DIR / "benchmarks" / "datasets"
    sessions_dir: Path = BASE_DIR / "backend" / ".sessions"

    def resolved_base_url(self) -> str:
        if self.llm_base_url:
            return self.llm_base_url
        return PROVIDER_DEFAULT_URLS.get(
            self.llm_provider, PROVIDER_DEFAULT_URLS["openrouter"]
        )


def get_settings() -> Settings:
    """Return fresh settings instance."""
    return Settings()
