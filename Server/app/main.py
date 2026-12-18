"""FastAPI application entrypoint for the Alcovia assistant tool layer."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.seeder import ensure_schema, seed_database
from app.exceptions.handlers import register_exception_handlers
from app.routes import system, tools


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize schema and idempotently seed dataset on startup."""
    ensure_schema(engine)
    with SessionLocal() as db:
        seed_database(db, reset_existing=False)

    log_path = get_settings().actions_log_path
    if not log_path.exists():
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.touch()

    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    application = FastAPI(
        title="Alcovia Assistant Tool Layer",
        version="1.0.0",
        description="Deterministic, privacy-enforcing HTTP tool service for the Alcovia AI assistant.",
        lifespan=lifespan,
    )
    register_exception_handlers(application)
    application.include_router(tools.router)
    application.include_router(system.router)
    return application


app = create_app()
