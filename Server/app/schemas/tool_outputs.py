"""Strict allowlist serializers matching sample_calls.json exactly."""

from __future__ import annotations

from typing import Any

from app.core.clock import format_ist
from app.models.entities import (
    EscalationTask,
    FAQ,
    FeedbackEntry,
    ProgressLog,
    Roadmap,
    SessionRecord,
    Student,
)


def serialize_student(student: Student) -> dict[str, Any]:
    """Allowlist public student fields (never phone, joined_on, or parent_ids)."""
    return {
        "student_id": student.student_id,
        "name": student.name,
        "grade": student.grade,
        "coach_id": student.coach_id,
        "status": student.status,
    }


def serialize_roadmap(roadmap: Roadmap) -> dict[str, Any]:
    """Serialize a student's roadmap goals and milestones in exact sample_calls.json shape."""
    return {
        "student_id": roadmap.student_id,
        "updated_at": roadmap.updated_at.isoformat(),
        "goals": [
            {
                "goal_id": goal.goal_id,
                "title": goal.title,
                "milestones": [
                    {
                        "milestone_id": ms.milestone_id,
                        "title": ms.title,
                        "status": ms.status,
                        "due_date": ms.due_date.isoformat(),
                    }
                    for ms in goal.milestones
                ],
            }
            for goal in roadmap.goals
        ],
    }


def serialize_session(session: SessionRecord) -> dict[str, Any]:
    """Allowlist family-safe session fields (never internal_note or mentor_id)."""
    return {
        "session_id": session.session_id,
        "student_id": session.student_id,
        "type": session.type,
        "mentor_name": session.mentor_name,
        "start": format_ist(session.start),
        "duration_min": session.duration_min,
        "status": session.status,
        "summary": session.summary_for_family,
    }


def serialize_progress_entry(entry: ProgressLog) -> dict[str, Any]:
    """Allowlist progress log fields (never logged_by)."""
    return {
        "log_id": entry.log_id,
        "student_id": entry.student_id,
        "date": entry.date.isoformat(),
        "text": entry.text,
    }


def serialize_faq(faq: FAQ) -> dict[str, Any]:
    """Allowlist FAQ output fields (never category or internal audience flags)."""
    return {
        "faq_id": faq.faq_id,
        "question": faq.question,
        "answer": faq.answer,
        "updated_at": faq.updated_at.isoformat(),
    }


def serialize_escalation_task(task: EscalationTask) -> dict[str, Any]:
    """Serialize created coach escalation task."""
    return {
        "task_id": task.task_id,
        "student_id": task.student_id,
        "coach_id": task.coach_id,
        "reason": task.reason,
    }


def serialize_feedback(entry: FeedbackEntry) -> dict[str, Any]:
    """Serialize logged feedback confirmation."""
    return {
        "feedback_id": entry.feedback_id,
        "student_id": entry.student_id,
    }
