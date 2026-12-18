"""Tool catalog metadata and clean JSON schemas exposed via GET /tools."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from app.schemas.tool_args import (
    EscalateToCoachArgs,
    GetProgressArgs,
    GetRoadmapArgs,
    ListSessionsArgs,
    ListStudentsArgs,
    LogFeedbackArgs,
    RescheduleSessionArgs,
    SearchFaqsArgs,
)


@dataclass(frozen=True)
class ToolDefinition:
    """Metadata and schema definition for one assistant tool."""

    name: str
    description: str
    args_model: type[BaseModel]

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize tool metadata and clean JSON Schema for LLM consumption."""
        raw_schema = self.args_model.model_json_schema(by_alias=True)
        # Strip top-level title noise while keeping properties, required, and additionalProperties.
        raw_schema.pop("title", None)
        for prop in raw_schema.get("properties", {}).values():
            prop.pop("title", None)
        return {
            "name": self.name,
            "description": self.description,
            "parameters": raw_schema,
        }


_ERROR_CODES_NOTE = (
    "Errors return ok=false with error.code in: forbidden (unauthorized or unknown caller), "
    "not_found (missing resource/tool), invalid_request (bad args or policy violation), "
    "needs_clarification (ambiguous input)."
)

TOOL_DEFINITIONS: tuple[ToolDefinition, ...] = (
    ToolDefinition(
        name="list_students",
        description=(
            "List the students the authenticated caller is authorized to act for (self for teen, linked children for parent, assigned students for coach). "
            "Optionally filter by a case-insensitive substring of the student's name. "
            "Call this first when the user refers to a student by name or you need a student_id; if multiple students match (e.g., two Aaravs), ask the user which one they mean. "
            + _ERROR_CODES_NOTE
        ),
        args_model=ListStudentsArgs,
    ),
    ToolDefinition(
        name="get_roadmap",
        description=(
            "Retrieve a student's personal roadmap of goals and milestones (with statuses and due dates). "
            "Requires a valid student_id the caller is authorized to access. "
            "Note: the roadmap's updated_at date may lag behind newer coach progress logs—cross-check with get_progress if recent milestone status matters. "
            "Returns not_found if a newly joined student has no roadmap yet. "
            + _ERROR_CODES_NOTE
        ),
        args_model=GetRoadmapArgs,
    ),
    ToolDefinition(
        name="list_sessions",
        description=(
            "List a student's mentor sessions sorted by start time (earliest first) in IST (+05:30). "
            "Pass status='upcoming' for future scheduled sessions only, status='past' for past/completed sessions, or omit status to return all sessions (including cancelled ones). "
            "Returns family-safe summaries only; internal coach/mentor notes are never included. "
            + _ERROR_CODES_NOTE
        ),
        args_model=ListSessionsArgs,
    ),
    ToolDefinition(
        name="get_progress",
        description=(
            "Fetch dated coach progress log entries for an authorized student, sorted earliest first. "
            "Optional 'from' and 'to' filters are inclusive and must use strict YYYY-MM-DD format (e.g., '2026-12-01'). "
            + _ERROR_CODES_NOTE
        ),
        args_model=GetProgressArgs,
    ),
    ToolDefinition(
        name="search_faqs",
        description=(
            "Search Alcovia program FAQs using natural-language keywords or a question. "
            "Returns only FAQs permitted for the caller's role (internal coach policies are hidden from teens and parents) and excludes superseded outdated policies so only the latest policy appears. "
            "Returns an empty list if no FAQ clearly matches; do not guess when results are empty. "
            + _ERROR_CODES_NOTE
        ),
        args_model=SearchFaqsArgs,
    ),
    ToolDefinition(
        name="reschedule_session",
        description=(
            "Move an upcoming scheduled session to a new date and time. "
            "Requires session_id and new_datetime in ISO-8601 format with an explicit timezone offset (e.g., '2026-12-28T17:30:00+05:30'); omitting a timezone returns needs_clarification. "
            "Enforces all program rules: caller must be authorized for the student, student must not be paused, session must be upcoming and scheduled, at least 12 hours' notice before the existing session start is required, max 3 reschedules per student per calendar month, no sessions during winter break (30 Dec to 3 Jan IST), no overlap with the student's or mentor's other scheduled sessions, and no-op moves to the exact current time are rejected. "
            + _ERROR_CODES_NOTE
        ),
        args_model=RescheduleSessionArgs,
    ),
    ToolDefinition(
        name="escalate_to_coach",
        description=(
            "Create a follow-up task for the student's assigned guidance coach (for example: mentor change, schedule clash, pause request, or billing question). "
            "Only teens and parents may escalate to a coach; coaches cannot escalate a task to themselves (returns invalid_request). "
            "Provide a concise reason and a clear summary of what the coach needs to do. "
            + _ERROR_CODES_NOTE
        ),
        args_model=EscalateToCoachArgs,
    ),
    ToolDefinition(
        name="log_feedback",
        description=(
            "Record feedback, praise, or a complaint about the program for an authorized student. "
            "Available to teens, parents, and coaches for students they can access. "
            + _ERROR_CODES_NOTE
        ),
        args_model=LogFeedbackArgs,
    ),
)

TOOL_MAP: dict[str, ToolDefinition] = {tool.name: tool for tool in TOOL_DEFINITIONS}
