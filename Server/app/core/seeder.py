"""Idempotent data loader, normalization pipeline, and reset handler."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.clock import parse_iso_datetime, parse_seed_date
from app.core.config import get_settings
from app.core.database import Base, engine
from app.models.entities import (
    Coach,
    EscalationTask,
    FAQ,
    FeedbackEntry,
    Goal,
    Milestone,
    Parent,
    ProgressLog,
    RescheduleRecord,
    Roadmap,
    SessionRecord,
    Student,
    parent_students,
)

_SEED_LOCK = threading.Lock()


def ensure_schema(bind_engine=engine) -> None:
    """Create database tables if they do not yet exist."""
    Base.metadata.create_all(bind=bind_engine)


def _load_json(data_dir: Path, filename: str) -> list[dict[str, Any]]:
    path = data_dir / filename
    return json.loads(path.read_text(encoding="utf-8"))


def _clean_id(value: str) -> str:
    return value.strip().upper()


def _clean_name(value: str) -> str:
    return " ".join(value.split())


def _validate_bidirectional_links(
    students_raw: list[dict[str, Any]],
    parents_raw: list[dict[str, Any]],
    coaches_raw: list[dict[str, Any]],
) -> None:
    """Verify student<->parent and student<->coach links agree on both sides."""
    student_parent_pairs = {
        (_clean_id(s["student_id"]), _clean_id(pid))
        for s in students_raw
        for pid in s["parent_ids"]
    }
    parent_student_pairs = {
        (_clean_id(sid), _clean_id(p["parent_id"]))
        for p in parents_raw
        for sid in p["student_ids"]
    }
    if student_parent_pairs != parent_student_pairs:
        raise RuntimeError(
            "Inconsistent student-parent links between students.json and parents.json."
        )

    student_coach_pairs = {
        (_clean_id(s["student_id"]), _clean_id(s["coach_id"]))
        for s in students_raw
    }
    coach_student_pairs = {
        (_clean_id(sid), _clean_id(c["coach_id"]))
        for c in coaches_raw
        for sid in c["student_ids"]
    }
    if student_coach_pairs != coach_student_pairs:
        raise RuntimeError(
            "Inconsistent student-coach links between students.json and coaches.json."
        )


def _clear_all_tables(db: Session) -> None:
    """Delete all rows in reverse foreign-key order inside the active transaction."""
    for model in (
        FeedbackEntry,
        EscalationTask,
        RescheduleRecord,
        ProgressLog,
        SessionRecord,
        Milestone,
        Goal,
        Roadmap,
    ):
        db.execute(delete(model))
    db.execute(delete(parent_students))
    for model in (Student, Parent, Coach, FAQ):
        db.execute(delete(model))


def clear_actions_log(log_path: Path | None = None) -> None:
    """Create or truncate actions_log.jsonl cleanly."""
    target = log_path or get_settings().actions_log_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("", encoding="utf-8")


def seed_database(
    db: Session,
    *,
    data_dir: Path | None = None,
    reset_existing: bool = False,
) -> None:
    """Populate the database from pristine JSON files, normalizing messy records."""
    resolved_dir = data_dir or get_settings().data_dir

    with _SEED_LOCK:
        if not reset_existing:
            existing_coaches = db.scalar(select(func.count()).select_from(Coach)) or 0
            if existing_coaches > 0:
                return

        if reset_existing:
            _clear_all_tables(db)

        coaches_raw = _load_json(resolved_dir, "coaches.json")
        parents_raw = _load_json(resolved_dir, "parents.json")
        students_raw = _load_json(resolved_dir, "students.json")
        roadmaps_raw = _load_json(resolved_dir, "roadmaps.json")
        sessions_raw = _load_json(resolved_dir, "sessions.json")
        progress_raw = _load_json(resolved_dir, "progress_logs.json")
        faqs_raw = _load_json(resolved_dir, "faqs.json")

        _validate_bidirectional_links(students_raw, parents_raw, coaches_raw)

        db.add_all(
            Coach(
                coach_id=_clean_id(item["coach_id"]),
                name=_clean_name(item["name"]),
                email=item["email"].strip(),
            )
            for item in coaches_raw
        )
        db.add_all(
            Parent(
                parent_id=_clean_id(item["parent_id"]),
                name=_clean_name(item["name"]),
                phone=item["phone"].strip(),
                email=item["email"].strip(),
            )
            for item in parents_raw
        )
        db.flush()

        db.add_all(
            Student(
                student_id=_clean_id(item["student_id"]),
                name=_clean_name(item["name"]),
                grade=int(item["grade"]),
                coach_id=_clean_id(item["coach_id"]),
                status=item["status"].strip().lower(),
                joined_on=parse_seed_date(item["joined_on"]),
                phone=item["phone"].strip(),
            )
            for item in students_raw
        )
        db.flush()

        link_rows = [
            {"parent_id": _clean_id(pid), "student_id": _clean_id(s["student_id"])}
            for s in students_raw
            for pid in s["parent_ids"]
        ]
        if link_rows:
            db.execute(parent_students.insert(), link_rows)

        for rm in roadmaps_raw:
            student_id = _clean_id(rm["student_id"])
            db.add(
                Roadmap(
                    student_id=student_id,
                    updated_at=parse_seed_date(rm["updated_at"]),
                )
            )
            for g_idx, goal in enumerate(rm["goals"]):
                goal_id = _clean_id(goal["goal_id"])
                db.add(
                    Goal(
                        goal_id=goal_id,
                        student_id=student_id,
                        title=goal["title"].strip(),
                        position=g_idx,
                    )
                )
                for m_idx, ms in enumerate(goal["milestones"]):
                    db.add(
                        Milestone(
                            milestone_id=_clean_id(ms["milestone_id"]),
                            goal_id=goal_id,
                            title=ms["title"].strip(),
                            status=ms["status"].strip().lower(),
                            due_date=parse_seed_date(ms["due_date"]),
                            position=m_idx,
                        )
                    )

        # Deduplicate duplicate session rows (e.g. S057 appears twice in sessions.json).
        seen_sessions: set[str] = set()
        for item in sessions_raw:
            session_id = _clean_id(item["session_id"])
            if session_id in seen_sessions:
                continue
            seen_sessions.add(session_id)

            raw_summary = item.get("summary_for_family")
            summary_clean = raw_summary.strip() if isinstance(raw_summary, str) else None
            if summary_clean == "":
                summary_clean = None

            raw_note = item.get("internal_note")
            note_clean = raw_note.strip() if isinstance(raw_note, str) else None
            if note_clean == "":
                note_clean = None

            db.add(
                SessionRecord(
                    session_id=session_id,
                    student_id=_clean_id(item["student_id"]),
                    mentor_id=_clean_id(item["mentor_id"]),
                    mentor_name=_clean_name(item["mentor_name"]),
                    type=item["type"].strip(),
                    start=parse_iso_datetime(item["start"]),
                    duration_min=int(item["duration_min"]),
                    status=item["status"].strip().lower(),
                    internal_note=note_clean,
                    summary_for_family=summary_clean,
                )
            )

        db.add_all(
            ProgressLog(
                log_id=_clean_id(item["log_id"]),
                student_id=_clean_id(item["student_id"]),
                date=parse_seed_date(item["date"]),
                text=item["text"].strip(),
                logged_by=_clean_id(item["logged_by"]),
            )
            for item in progress_raw
        )

        db.add_all(
            FAQ(
                faq_id=_clean_id(item["faq_id"]),
                question=item["question"].strip(),
                answer=item["answer"].strip(),
                category=item["category"].strip().lower(),
                updated_at=parse_seed_date(item["updated_at"]),
                audience=item["audience"].strip().lower(),
            )
            for item in faqs_raw
        )

        db.commit()


def reset_all(
    db: Session,
    *,
    data_dir: Path | None = None,
    log_path: Path | None = None,
) -> None:
    """Restore initial synthetic state and clear actions_log.jsonl."""
    ensure_schema(db.get_bind())
    seed_database(db, data_dir=data_dir, reset_existing=True)
    clear_actions_log(log_path=log_path)
