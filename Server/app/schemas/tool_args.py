"""Strict Pydantic v2 argument schemas for all eight tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_required_id(value: str, field_name: str) -> str:
    cleaned = value.strip().upper()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    return cleaned


def _clean_required_text(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    return cleaned


class ListStudentsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(
        default=None,
        description="Optional student name filter (case-insensitive substring match). Omit to list all students you can access.",
    )

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required_text(value, "name")


class GetRoadmapArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: str = Field(
        ...,
        min_length=1,
        description="Student ID (e.g., 'ST001'). Call list_students first if you do not have the student_id.",
    )

    @field_validator("student_id")
    @classmethod
    def _validate_student_id(cls, value: str) -> str:
        return _clean_required_id(value, "student_id")


class ListSessionsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: str = Field(
        ...,
        min_length=1,
        description="Student ID (e.g., 'ST001').",
    )
    status: Literal["upcoming", "past"] | None = Field(
        default=None,
        description="Optional filter: 'upcoming' for future scheduled sessions, 'past' for past/completed sessions, or omit for all sessions.",
    )

    @field_validator("student_id")
    @classmethod
    def _validate_student_id(cls, value: str) -> str:
        return _clean_required_id(value, "student_id")


class GetProgressArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    student_id: str = Field(
        ...,
        min_length=1,
        description="Student ID (e.g., 'ST012').",
    )
    from_date: str | None = Field(
        default=None,
        alias="from",
        description="Optional inclusive start date in strict YYYY-MM-DD format (e.g., '2026-11-01').",
    )
    to_date: str | None = Field(
        default=None,
        alias="to",
        description="Optional inclusive end date in strict YYYY-MM-DD format (e.g., '2026-12-21').",
    )

    @field_validator("student_id")
    @classmethod
    def _validate_student_id(cls, value: str) -> str:
        return _clean_required_id(value, "student_id")

    @field_validator("from_date", "to_date")
    @classmethod
    def _validate_date_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required_text(value, "date")


class SearchFaqsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        ...,
        min_length=1,
        description="Natural-language question or keywords to search program FAQs.",
    )

    @field_validator("query")
    @classmethod
    def _validate_query(cls, value: str) -> str:
        return _clean_required_text(value, "query")


class RescheduleSessionArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(
        ...,
        min_length=1,
        description="Session ID to reschedule (e.g., 'S005'). Must be an upcoming scheduled session.",
    )
    new_datetime: str = Field(
        ...,
        min_length=1,
        description="New start datetime in ISO-8601 format with explicit timezone offset (e.g., '2026-12-28T17:30:00+05:30').",
    )

    @field_validator("session_id")
    @classmethod
    def _validate_session_id(cls, value: str) -> str:
        return _clean_required_id(value, "session_id")

    @field_validator("new_datetime")
    @classmethod
    def _validate_new_datetime(cls, value: str) -> str:
        return _clean_required_text(value, "new_datetime")


class EscalateToCoachArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: str = Field(
        ...,
        min_length=1,
        description="Student ID (e.g., 'ST009').",
    )
    reason: str = Field(
        ...,
        min_length=1,
        description="Short category or reason for escalating to the coach (e.g., 'mentor_change', 'schedule_conflict', 'fee_query').",
    )
    summary: str = Field(
        ...,
        min_length=1,
        description="Clear summary of the issue and requested follow-up for the coach.",
    )

    @field_validator("student_id")
    @classmethod
    def _validate_student_id(cls, value: str) -> str:
        return _clean_required_id(value, "student_id")

    @field_validator("reason")
    @classmethod
    def _validate_reason(cls, value: str) -> str:
        return _clean_required_text(value, "reason")

    @field_validator("summary")
    @classmethod
    def _validate_summary(cls, value: str) -> str:
        return _clean_required_text(value, "summary")


class LogFeedbackArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: str = Field(
        ...,
        min_length=1,
        description="Student ID (e.g., 'ST010').",
    )
    text: str = Field(
        ...,
        min_length=1,
        description="Feedback, praise, or complaint text to record for the student.",
    )

    @field_validator("student_id")
    @classmethod
    def _validate_student_id(cls, value: str) -> str:
        return _clean_required_id(value, "student_id")

    @field_validator("text")
    @classmethod
    def _validate_text(cls, value: str) -> str:
        return _clean_required_text(value, "text")
