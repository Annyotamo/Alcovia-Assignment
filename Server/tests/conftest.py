"""Shared pytest fixtures configuring isolated SQLite DB and temporary actions_log.jsonl."""

from __future__ import annotations

import json
import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import config, database, seeder

DATA_DIR = Path(__file__).resolve().parents[2] / "Assignment Info" / "data"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Provide a TestClient backed by an isolated SQLite DB and temp actions_log.jsonl."""
    # Force SQLite path even if a developer has DATABASE_URL in their local environment.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    test_db_path = tmp_path / "test_alcovia.db"
    test_log_path = tmp_path / "actions_log.jsonl"
    monkeypatch.setenv("ALCOVIA_ACTIONS_LOG", str(test_log_path))

    test_url = f"sqlite:///{test_db_path.as_posix()}"
    test_engine = database.build_engine(test_url)
    test_session_local = database.sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(database, "SessionLocal", test_session_local)

    # Rebind app.main references as well so lifespan uses the isolated engine/session.
    from app import main as app_main

    monkeypatch.setattr(app_main, "engine", test_engine)
    monkeypatch.setattr(app_main, "SessionLocal", test_session_local)

    app = app_main.create_app()
    with TestClient(app) as test_client:
        yield test_client

    test_engine.dispose()


@pytest.fixture()
def actions_log_path() -> Path:
    """Return the active isolated actions_log.jsonl path configured for the test."""
    return Path(os.environ["ALCOVIA_ACTIONS_LOG"])


def load_sample_calls() -> list[dict]:
    """Load expected request/response pairs from sample_calls.json."""
    return json.loads((DATA_DIR / "sample_calls.json").read_text(encoding="utf-8"))
