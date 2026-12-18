"""Centralized caller identity verification and Relationship-Based Access Control (ReBAC)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.exceptions.domain import ForbiddenError
from app.models.entities import Coach, Parent, SessionRecord, Student, parent_students
from app.schemas.envelope import CallerRole

# Strict fail-closed allowlist of FAQ audiences visible to each role.
ALLOWED_FAQ_AUDIENCES: dict[CallerRole, frozenset[str]] = {
    "teen": frozenset({"all"}),
    "parent": frozenset({"all"}),
    "coach": frozenset({"all", "internal"}),
}


@dataclass(frozen=True)
class CallerIdentity:
    """Verified caller identity and role."""

    caller_id: str
    role: CallerRole


def verify_caller(db: Session, caller_id: str, role: CallerRole) -> CallerIdentity:
    """Verify that caller_id exists for the claimed role."""
    model_by_role = {
        "teen": (Student, Student.student_id),
        "parent": (Parent, Parent.parent_id),
        "coach": (Coach, Coach.coach_id),
    }
    entry = model_by_role.get(role)
    if entry is None:
        raise ForbiddenError("Caller role is not recognized.")

    model, pk_col = entry
    exists = db.scalar(select(pk_col).where(pk_col == caller_id))
    if exists is None:
        raise ForbiddenError(f"Caller '{caller_id}' is not authorized for role '{role}'.")
    return CallerIdentity(caller_id=caller_id, role=role)


def get_authorized_student_ids(db: Session, caller: CallerIdentity) -> set[str]:
    """Return the exact set of student IDs the verified caller is permitted to access."""
    if caller.role == "teen":
        return {caller.caller_id}
    if caller.role == "parent":
        rows = db.scalars(
            select(parent_students.c.student_id).where(
                parent_students.c.parent_id == caller.caller_id
            )
        ).all()
        return set(rows)
    if caller.role == "coach":
        rows = db.scalars(
            select(Student.student_id).where(Student.coach_id == caller.caller_id)
        ).all()
        return set(rows)
    return set()


def authorize_student_access(
    db: Session,
    caller: CallerIdentity,
    student_id: str,
) -> Student:
    """Authorize caller access to student_id, using anti-enumeration (forbidden for unauthorized or missing IDs)."""
    authorized_ids = get_authorized_student_ids(db, caller)
    if student_id not in authorized_ids:
        raise ForbiddenError(
            f"Caller '{caller.caller_id}' ({caller.role}) is not authorized to access student '{student_id}'."
        )
    student = db.get(Student, student_id)
    if student is None:
        raise ForbiddenError(
            f"Caller '{caller.caller_id}' ({caller.role}) is not authorized to access student '{student_id}'."
        )
    return student


def authorize_session_access(
    db: Session,
    caller: CallerIdentity,
    session_id: str,
) -> tuple[SessionRecord, Student]:
    """Authorize caller access to a session by checking ownership of its linked student."""
    session = db.get(SessionRecord, session_id)
    if session is None:
        raise ForbiddenError(
            f"Caller '{caller.caller_id}' ({caller.role}) is not authorized to access session '{session_id}'."
        )
    student = authorize_student_access(db, caller, session.student_id)
    return session, student


def get_allowed_faq_audiences(caller: CallerIdentity) -> frozenset[str]:
    """Return the strict allowlist of FAQ audience values visible to this caller."""
    return ALLOWED_FAQ_AUDIENCES.get(caller.role, frozenset())
