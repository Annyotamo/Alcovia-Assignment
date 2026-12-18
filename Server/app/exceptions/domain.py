"""Domain exception hierarchy mapped directly to the tool error contract."""

from __future__ import annotations

from typing import Literal

ErrorCode = Literal["forbidden", "not_found", "invalid_request", "needs_clarification"]


class ToolError(Exception):
    """Base exception for deterministic tool-layer refusals and validation errors."""

    code: ErrorCode = "invalid_request"

    def __init__(self, message: str, *, code: ErrorCode | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        self.message = message


class ForbiddenError(ToolError):
    """Caller is unauthenticated or not authorized for the requested resource or action."""

    code: ErrorCode = "forbidden"


class NotFoundError(ToolError):
    """Requested resource or tool does not exist."""

    code: ErrorCode = "not_found"


class InvalidRequestError(ToolError):
    """Malformed arguments or business-rule violation."""

    code: ErrorCode = "invalid_request"


class NeedsClarificationError(ToolError):
    """Input is ambiguous or lacks required context (for example, missing timezone)."""

    code: ErrorCode = "needs_clarification"
