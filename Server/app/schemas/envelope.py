"""Standardized request and response envelopes for POST /tools/<tool_name>."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.exceptions.domain import ErrorCode

CallerRole = Literal["teen", "parent", "coach"]


class ToolRequest(BaseModel):
    """Inbound tool-call envelope sent by the app/assistant."""

    model_config = ConfigDict(extra="forbid")

    caller_id: str = Field(..., min_length=1, description="Authenticated caller ID (e.g., ST001, P007, C01).")
    role: CallerRole = Field(..., description="Authenticated caller role: teen, parent, or coach.")
    args: dict[str, Any] = Field(default_factory=dict, description="Tool-specific arguments object.")

    @field_validator("caller_id")
    @classmethod
    def _normalize_caller_id(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("caller_id must not be empty.")
        return cleaned


class ErrorDetail(BaseModel):
    """Error payload returned when ok is false."""

    code: ErrorCode
    message: str


class ToolSuccessResponse(BaseModel):
    """Success envelope returned when ok is true."""

    ok: Literal[True] = True
    data: dict[str, Any]


class ToolErrorResponse(BaseModel):
    """Error envelope returned when ok is false."""

    ok: Literal[False] = False
    error: ErrorDetail
