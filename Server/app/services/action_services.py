"""Action-tool services: reschedule_session, escalate_to_coach, log_feedback."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.authz import (
    CallerIdentity,
    authorize_session_access,
    authorize_student_access,
)
from app.core.clock import (
    MissingTimezoneError,
    format_ist,
    get_now,
    parse_iso_datetime,
    to_ist,
    to_utc,
)
from app.exceptions.domain import InvalidRequestError, NeedsClarificationError
from app.repositories import action_repo, read_repo
from app.schemas.tool_args import (
    EscalateToCoachArgs,
    LogFeedbackArgs,
    RescheduleSessionArgs,
)
from app.schemas.tool_outputs import (
    serialize_escalation_task,
    serialize_feedback,
    serialize_session,
)

MIN_RESCHEDULE_NOTICE = timedelta(hours=12)
MAX_RESCHEDULES_PER_MONTH = 3
WINTER_BREAK_START = date(2026, 12, 30)
WINTER_BREAK_END = date(2027, 1, 3)


def _falls_in_winter_break_ist(start_dt, duration_min: int) -> bool:
    """Check in Asia/Kolkata whether a session slot overlaps 2026-12-30..2027-01-03."""
    start_ist = to_ist(start_dt)
    end_ist = to_ist(start_dt + timedelta(minutes=duration_min))
    start_day = start_ist.date()
    end_day = (end_ist - timedelta(microseconds=1)).date()
    return not (end_day < WINTER_BREAK_START or start_day > WINTER_BREAK_END)


def reschedule_session(
    db: Session,
    caller: CallerIdentity,
    args: RescheduleSessionArgs,
) -> dict[str, Any]:
    """Move an upcoming scheduled session after validating auth, notice, quota, blackout, and overlaps."""
    session, student = authorize_session_access(db, caller, args.session_id)

    if student.status != "active":
        raise InvalidRequestError(
            f"Cannot reschedule sessions while student '{student.student_id}' has status '{student.status}'."
        )

    now = get_now()

    if session.status != "scheduled":
        raise InvalidRequestError(
            f"Session '{session.session_id}' has status '{session.status}' and cannot be rescheduled."
        )
    if session.start <= now:
        raise InvalidRequestError(
            f"Session '{session.session_id}' is already in the past and cannot be rescheduled."
        )
    if (session.start - now) < MIN_RESCHEDULE_NOTICE:
        raise InvalidRequestError(
            "Sessions can only be rescheduled with at least 12 hours' notice before the scheduled start time."
        )

    try:
        new_start = parse_iso_datetime(args.new_datetime)
    except MissingTimezoneError as exc:
        raise NeedsClarificationError(str(exc)) from exc
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc

    if to_utc(new_start) == to_utc(session.start):
        raise InvalidRequestError(
            "new_datetime matches the session's current scheduled start time."
        )
    if new_start <= now:
        raise InvalidRequestError("new_datetime must be in the future.")

    if _falls_in_winter_break_ist(new_start, session.duration_min):
        raise InvalidRequestError(
            "Sessions cannot be scheduled during winter break (2026-12-30 to 2027-01-03 IST)."
        )

    quota_month = to_ist(now).strftime("%Y-%m")
    used_reschedules = read_repo.count_reschedules_in_month(db, student.student_id, quota_month)
    if used_reschedules >= MAX_RESCHEDULES_PER_MONTH:
        raise InvalidRequestError(
            f"Student '{student.student_id}' has already used all {MAX_RESCHEDULES_PER_MONTH} reschedules allowed for {quota_month}."
        )

    new_end = new_start + timedelta(minutes=session.duration_min)
    conflicts = read_repo.find_conflicting_sessions(
        db,
        exclude_session_id=session.session_id,
        student_id=student.student_id,
        mentor_id=session.mentor_id,
        window_start=new_start,
        window_end=new_end,
    )
    if conflicts:
        raise InvalidRequestError(
            f"Requested time conflicts with an existing scheduled session ({conflicts[0].session_id})."
        )

    old_start = session.start
    updated = action_repo.save_reschedule(
        db,
        session=session,
        old_start=old_start,
        new_start=new_start,
        caller_id=caller.caller_id,
        caller_role=caller.role,
        quota_month=quota_month,
        now_dt=now,
    )
    action_repo.append_action_log(
        tool="reschedule_session",
        caller_id=caller.caller_id,
        role=caller.role,
        payload={
            "session_id": updated.session_id,
            "student_id": updated.student_id,
            "old_start": format_ist(old_start),
            "new_start": format_ist(updated.start),
        },
    )
    return {"session": serialize_session(updated)}


def escalate_to_coach(
    db: Session,
    caller: CallerIdentity,
    args: EscalateToCoachArgs,
) -> dict[str, Any]:
    """Create a follow-up task for the student's coach (teens and parents only)."""
    student = authorize_student_access(db, caller, args.student_id)
    if caller.role == "coach":
        raise InvalidRequestError(
            "Coaches cannot escalate tasks to themselves; only teens or parents may escalate to a coach."
        )

    now = get_now()
    task = action_repo.create_escalation_task(
        db,
        student_id=student.student_id,
        coach_id=student.coach_id,
        caller_id=caller.caller_id,
        caller_role=caller.role,
        reason=args.reason,
        summary=args.summary,
        now_dt=now,
    )
    action_repo.append_action_log(
        tool="escalate_to_coach",
        caller_id=caller.caller_id,
        role=caller.role,
        payload={
            "task_id": task.task_id,
            "student_id": task.student_id,
            "coach_id": task.coach_id,
            "reason": task.reason,
            "summary": task.summary,
        },
    )
    return {"task": serialize_escalation_task(task)}


def log_feedback(
    db: Session,
    caller: CallerIdentity,
    args: LogFeedbackArgs,
) -> dict[str, Any]:
    """Record feedback or a complaint for an authorized student."""
    student = authorize_student_access(db, caller, args.student_id)

    now = get_now()
    entry = action_repo.create_feedback_entry(
        db,
        student_id=student.student_id,
        caller_id=caller.caller_id,
        caller_role=caller.role,
        text=args.text,
        now_dt=now,
    )
    action_repo.append_action_log(
        tool="log_feedback",
        caller_id=caller.caller_id,
        role=caller.role,
        payload={
            "feedback_id": entry.feedback_id,
            "student_id": entry.student_id,
            "text": entry.text,
        },
    )
    return {"feedback": serialize_feedback(entry)}
