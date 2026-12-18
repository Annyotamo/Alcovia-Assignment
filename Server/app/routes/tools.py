"""Tool discovery and execution endpoints: GET /tools and POST /tools/{tool_name}."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.envelope import ToolRequest, ToolSuccessResponse
from app.schemas.registry import TOOL_DEFINITIONS
from app.services.dispatcher import dispatch_tool

router = APIRouter(tags=["tools"])


@router.get("/tools")
def list_tools() -> list[dict[str, Any]]:
    """Return all available tools with LLM-oriented descriptions and JSON argument schemas."""
    return [tool.to_public_dict() for tool in TOOL_DEFINITIONS]


@router.post("/tools/{tool_name}", response_model=ToolSuccessResponse)
def call_tool(
    tool_name: str,
    payload: ToolRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Execute a tool deterministically on behalf of the authenticated caller."""
    data = dispatch_tool(db, tool_name, payload)
    return {"ok": True, "data": data}
