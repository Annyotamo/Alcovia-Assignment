"""Action persistence repository and deterministic actions_log.jsonl writer."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.clock import format_ist, get_now
from app.core.config import get_settings
from app.models.entities import (
    EscalationTask,
    FeedbackEntry,
    RescheduleRecord,
    SessionRecord,
)

_LOG_WRITE_LOCK = threading.Lock()
_ID_ALLOC_LOCK = threading.Lock()


def append_action_log(
    *,
    tool: str,
    caller_id: str,
    role: str,
    payload: dict[str, Any],
    log_path: Path | None = None,
) -> None:
    """Append a single JSON line for a successful action using the anchored meta.json clock."""
    target = log_path or get_settings().actions_log_path
    record = {
        "timestamp": format_ist(get_now()),
        "tool": tool,
        "caller_id": caller_id,
        "role": role,
        **payload,
    }
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _LOG_WRITE_LOCK:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write(line)


def save_reschedule(
    db: Session,
    *,
    session: SessionRecord,
    old_start: datetime,
    new_start: datetime,
    caller_id: str,
    caller_role: str,
    quota_month: str,
    now_dt: datetime,
) -> SessionRecord:
    """Update the session start time and record the reschedule event atomically."""
    session.start = new_start
    db.add(
        RescheduleRecord(
            session_id=session.session_id,
            student_id=session.student_id,
            caller_id=caller_id,
            caller_role=caller_role,
            old_start=old_start,
            new_start=new_start,
            quota_month=quota_month,
            created_at=now_dt,
        )
    )
    db.commit()
    db.refresh(session)
    return session


def create_escalation_task(
    db: Session,
    *,
    student_id: str,
    coach_id: str,
    caller_id: str,
    caller_role: str,
    reason: str,
    summary: str,
    now_dt: datetime,
) -> EscalationTask:
    """Create a coach escalation task with a deterministic T-0001 style ID."""
    with _ID_ALLOC_LOCK:
        existing_count = int(db.scalar(select(func.count()).select_from(EscalationTask)) or 0)
        task_id = f"T-{existing_count + 1:04d}"
        task = EscalationTask(
            task_id=task_id,
            student_id=student_id,
            coach_id=coach_id,
            caller_id=caller_id,
            caller_role=caller_role,
            reason=reason,
            summary=summary,
            created_at=now_dt,
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        return task


def create_feedback_entry(
    db: Session,
    *,
    student_id: str,
    caller_id: str,
    caller_role: str,
    text: str,
    now_dt: datetime,
) -> FeedbackEntry:
    """Create a feedback entry with a deterministic FB-0001 style ID."""
    with _ID_ALLOC_LOCK:
        existing_count = int(db.scalar(select(func.count()).select_from(FeedbackEntry)) or 0)
        feedback_id = f"FB-{existing_count + 1:04d}"
        entry = FeedbackEntry(
            feedback_id=feedback_id,
            student_id=student_id,
            caller_id=caller_id,
            caller_role=caller_role,
            text=text,
            created_at=now_dt,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry
