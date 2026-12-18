"""Central tool dispatcher: validates tool name, caller identity, and tool arguments."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.authz import CallerIdentity, verify_caller
from app.exceptions.domain import NotFoundError
from app.schemas.envelope import ToolRequest
from app.schemas.registry import TOOL_MAP
from app.services import action_services, read_services

ToolHandler = Callable[[Session, CallerIdentity, Any], dict[str, Any]]

_TOOL_HANDLERS: dict[str, ToolHandler] = {
    "list_students": read_services.list_students,
    "get_roadmap": read_services.get_roadmap,
    "list_sessions": read_services.list_sessions,
    "get_progress": read_services.get_progress,
    "search_faqs": read_services.search_faqs,
    "reschedule_session": action_services.reschedule_session,
    "escalate_to_coach": action_services.escalate_to_coach,
    "log_feedback": action_services.log_feedback,
}


def dispatch_tool(
    db: Session,
    tool_name: str,
    payload: ToolRequest,
) -> dict[str, Any]:
    """Verify tool existence, caller identity, and strict args before running the tool handler."""
    tool_def = TOOL_MAP.get(tool_name)
    handler = _TOOL_HANDLERS.get(tool_name)
    if tool_def is None or handler is None:
        raise NotFoundError(f"Unknown tool '{tool_name}'.")

    # Always verify caller identity before parsing/evaluating resource arguments.
    caller = verify_caller(db, payload.caller_id, payload.role)

    args_model: type[BaseModel] = tool_def.args_model
    validated_args = args_model.model_validate(payload.args)
    return handler(db, caller, validated_args)
