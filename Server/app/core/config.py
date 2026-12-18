"""Application configuration loaded cleanly from environment and defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BASE_DIR.parent

# Load Server/.env if present without overriding explicit process environment variables.
load_dotenv(BASE_DIR / ".env", override=False)

DEFAULT_SQLITE_URL = f"sqlite:///{(BASE_DIR / 'alcovia.db').as_posix()}"
DEFAULT_ACTIONS_LOG_PATH = BASE_DIR / "actions_log.jsonl"


def _resolve_data_dir() -> Path:
    """Resolve the synthetic dataset directory regardless of working directory."""
    env_dir = os.getenv("ALCOVIA_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()

    candidates = [
        REPO_ROOT / "Assignment Info" / "data",
        BASE_DIR / "data",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def _normalize_database_url(raw_url: str) -> str:
    """Normalize DATABASE_URL, falling back to local SQLite when blank."""
    cleaned = raw_url.strip()
    if not cleaned:
        return DEFAULT_SQLITE_URL
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    return cleaned


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for the tool service."""

    base_dir: Path
    data_dir: Path
    database_url: str
    actions_log_path: Path

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


def get_settings() -> Settings:
    """Build current Settings from environment variables and canonical paths."""
    raw_db_url = os.getenv("DATABASE_URL", "")
    raw_log_path = os.getenv("ALCOVIA_ACTIONS_LOG", "").strip()
    actions_log_path = (
        Path(raw_log_path).expanduser().resolve()
        if raw_log_path
        else DEFAULT_ACTIONS_LOG_PATH
    )
    return Settings(
        base_dir=BASE_DIR,
        data_dir=_resolve_data_dir(),
        database_url=_normalize_database_url(raw_db_url),
        actions_log_path=actions_log_path,
    )
