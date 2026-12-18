"""Read-only database queries cleanly separated from business rules."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.entities import (
    FAQ,
    Goal,
    ProgressLog,
    RescheduleRecord,
    Roadmap,
    SessionRecord,
    Student,
)


def list_students_by_ids(db: Session, student_ids: set[str]) -> list[Student]:
    """Return students matching an authorized ID set, ordered by student_id."""
    if not student_ids:
        return []
    stmt = (
        select(Student)
        .where(Student.student_id.in_(student_ids))
        .order_by(Student.student_id.asc())
    )
    return list(db.scalars(stmt).all())


def get_roadmap_with_tree(db: Session, student_id: str) -> Roadmap | None:
    """Fetch a student's roadmap with eager-loaded ordered goals and milestones."""
    stmt = (
        select(Roadmap)
        .where(Roadmap.student_id == student_id)
        .options(selectinload(Roadmap.goals).selectinload(Goal.milestones))
    )
    return db.scalar(stmt)


def list_student_sessions(db: Session, student_id: str) -> list[SessionRecord]:
    """Return all sessions for a student ordered by start time ascending."""
    stmt = (
        select(SessionRecord)
        .where(SessionRecord.student_id == student_id)
        .order_by(SessionRecord.start.asc(), SessionRecord.session_id.asc())
    )
    return list(db.scalars(stmt).all())


def find_conflicting_sessions(
    db: Session,
    *,
    exclude_session_id: str,
    student_id: str,
    mentor_id: str,
    window_start: datetime,
    window_end: datetime,
) -> list[SessionRecord]:
    """Find scheduled sessions for the same student or mentor that overlap [window_start, window_end)."""
    stmt = select(SessionRecord).where(
        SessionRecord.session_id != exclude_session_id,
        SessionRecord.status == "scheduled",
        (SessionRecord.student_id == student_id) | (SessionRecord.mentor_id == mentor_id),
    )
    candidates = db.scalars(stmt).all()
    conflicts: list[SessionRecord] = []
    for existing in candidates:
        existing_start = existing.start
        existing_end = existing_start + timedelta(minutes=existing.duration_min)
        # Half-open interval overlap: back-to-back sessions (end == start) do not conflict.
        if existing_start < window_end and window_start < existing_end:
            conflicts.append(existing)
    return conflicts


def count_reschedules_in_month(db: Session, student_id: str, quota_month: str) -> int:
    """Count how many reschedules a student has made in the given YYYY-MM month."""
    stmt = (
        select(func.count())
        .select_from(RescheduleRecord)
        .where(
            RescheduleRecord.student_id == student_id,
            RescheduleRecord.quota_month == quota_month,
        )
    )
    return int(db.scalar(stmt) or 0)


def list_progress_logs(
    db: Session,
    student_id: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[ProgressLog]:
    """Return progress entries for a student within an inclusive date range, earliest first."""
    stmt = select(ProgressLog).where(ProgressLog.student_id == student_id)
    if from_date is not None:
        stmt = stmt.where(ProgressLog.date >= from_date)
    if to_date is not None:
        stmt = stmt.where(ProgressLog.date <= to_date)
    stmt = stmt.order_by(ProgressLog.date.asc(), ProgressLog.log_id.asc())
    return list(db.scalars(stmt).all())


def list_faqs_for_audiences(db: Session, allowed_audiences: frozenset[str]) -> list[FAQ]:
    """Return FAQs whose audience is in the strict caller allowlist."""
    if not allowed_audiences:
        return []
    stmt = (
        select(FAQ)
        .where(FAQ.audience.in_(allowed_audiences))
        .order_by(FAQ.updated_at.desc(), FAQ.faq_id.desc())
    )
    return list(db.scalars(stmt).all())
