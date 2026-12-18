"""Domain exceptions and FastAPI error envelope handlers."""

from app.exceptions.domain import (
    ErrorCode,
    ForbiddenError,
    InvalidRequestError,
    NeedsClarificationError,
    NotFoundError,
    ToolError,
)

__all__ = [
    "ErrorCode",
    "ToolError",
    "ForbiddenError",
    "NotFoundError",
    "InvalidRequestError",
    "NeedsClarificationError",
]
