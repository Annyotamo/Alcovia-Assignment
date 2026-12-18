"""Centralized FastAPI exception handlers enforcing the standard JSON error envelope."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.exceptions.domain import ErrorCode, ToolError


def error_response(code: ErrorCode, message: str, status_code: int = 200) -> JSONResponse:
    """Build the standardized tool-layer error envelope."""
    return JSONResponse(
        status_code=status_code,
        content={
            "ok": False,
            "error": {
                "code": code,
                "message": message,
            },
        },
    )


def _format_validation_errors(errors: list[dict]) -> str:
    """Format Pydantic/FastAPI validation errors into concise LLM-readable text."""
    parts: list[str] = []
    for err in errors:
        loc = ".".join(str(segment) for segment in err.get("loc", []) if segment != "body")
        msg = err.get("msg", "Invalid value")
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "; ".join(parts) if parts else "Invalid request payload."


def register_exception_handlers(app: FastAPI) -> None:
    """Attach all error handlers so no FastAPI default {'detail': ...} response leaks."""

    @app.exception_handler(ToolError)
    async def _handle_tool_error(_request: Request, exc: ToolError) -> JSONResponse:
        return error_response(exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def _handle_request_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error_response("invalid_request", _format_validation_errors(exc.errors()))

    @app.exception_handler(ValidationError)
    async def _handle_pydantic_validation_error(
        _request: Request, exc: ValidationError
    ) -> JSONResponse:
        return error_response("invalid_request", _format_validation_errors(exc.errors()))

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code: ErrorCode = "not_found" if exc.status_code == 404 else "invalid_request"
        detail = str(exc.detail) if exc.detail else "Request could not be processed."
        return error_response(code, detail)
