"""Central configuration. Values come from environment variables (or a .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _env(name: str, default: str) -> str:
    value = os.getenv(name, default)
    return value.strip() if isinstance(value, str) else default


@dataclass(frozen=True)
class Settings:
    ai_provider: str = field(default_factory=lambda: _env("VERA_AI_PROVIDER", "demo").lower())
    anthropic_api_key: str = field(default_factory=lambda: _env("ANTHROPIC_API_KEY", ""))
    anthropic_model: str = field(default_factory=lambda: _env("VERA_ANTHROPIC_MODEL", "claude-sonnet-5-5"))
    google_api_key: str = field(default_factory=lambda: _env("GOOGLE_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: _env("VERA_GEMINI_MODEL", "gemini-2.0-flash"))
    db_path: Path = field(default_factory=lambda: ROOT_DIR / _env("VERA_DB_PATH", "data/vera.db"))
    upload_dir: Path = field(default_factory=lambda: ROOT_DIR / _env("VERA_UPLOAD_DIR", "data/uploads"))
    report_dir: Path = field(default_factory=lambda: ROOT_DIR / _env("VERA_REPORT_DIR", "generated_reports"))
    max_upload_bytes: int = field(default_factory=lambda: int(float(_env("VERA_MAX_UPLOAD_MB", "10")) * 1024 * 1024))
    allowed_extensions: tuple = (".pdf", ".docx", ".txt", ".csv")
    ai_max_retries: int = 2


def get_settings() -> Settings:
    return Settings()
