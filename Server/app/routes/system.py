"""System lifecycle endpoints: POST /reset and GET /health."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.seeder import reset_all
from app.schemas.envelope import ToolSuccessResponse

router = APIRouter(tags=["system"])


@router.get("/", response_model=ToolSuccessResponse)
def root() -> dict[str, Any]:
    """Service discovery summary for browsers or reviewers hitting the base URL."""
    return {
        "ok": True,
        "data": {
            "service": "Alcovia Assistant Tool Layer",
            "status": "running",
            "endpoints": {
                "docs": "/docs",
                "tools": "GET /tools",
                "call_tool": "POST /tools/{tool_name}",
                "reset": "POST /reset",
                "health": "GET /health",
            },
        },
    }


@router.post("/reset", response_model=ToolSuccessResponse)
def reset_state(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Restore original dataset and clear actions_log.jsonl for clean test runs."""
    reset_all(db)
    return {"ok": True, "data": {"status": "reset"}}


@router.get("/health", response_model=ToolSuccessResponse)
def healthcheck() -> dict[str, Any]:
    """Lightweight service health endpoint."""
    return {"ok": True, "data": {"status": "healthy"}}
