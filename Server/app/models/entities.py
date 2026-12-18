"""SQLAlchemy 2.0 ORM models for all Alcovia domain entities and action records."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import Column, Date, ForeignKey, Integer, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime

parent_students = Table(
    "parent_students",
    Base.metadata,
    Column("parent_id", String(32), ForeignKey("parents.parent_id", ondelete="CASCADE"), primary_key=True),
    Column("student_id", String(32), ForeignKey("students.student_id", ondelete="CASCADE"), primary_key=True),
)


class Coach(Base):
    __tablename__ = "coaches"

    coach_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)

    students: Mapped[list[Student]] = relationship(back_populates="coach")


class Parent(Base):
    __tablename__ = "parents"

    parent_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)

    students: Mapped[list[Student]] = relationship(
        secondary=parent_students,
        back_populates="parents",
    )


class Student(Base):
    __tablename__ = "students"

    student_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    grade: Mapped[int] = mapped_column(Integer, nullable=False)
    coach_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("coaches.coach_id"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    joined_on: Mapped[dt.date] = mapped_column(Date, nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)

    coach: Mapped[Coach] = relationship(back_populates="students")
    parents: Mapped[list[Parent]] = relationship(
        secondary=parent_students,
        back_populates="students",
    )
    roadmap: Mapped[Roadmap | None] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        uselist=False,
    )
    sessions: Mapped[list[SessionRecord]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
    )
    progress_logs: Mapped[list[ProgressLog]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
    )


class Roadmap(Base):
    __tablename__ = "roadmaps"

    student_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("students.student_id", ondelete="CASCADE"),
        primary_key=True,
    )
    updated_at: Mapped[dt.date] = mapped_column(Date, nullable=False)

    student: Mapped[Student] = relationship(back_populates="roadmap")
    goals: Mapped[list[Goal]] = relationship(
        back_populates="roadmap",
        cascade="all, delete-orphan",
        order_by="Goal.position",
    )


class Goal(Base):
    __tablename__ = "goals"

    goal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    student_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("roadmaps.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    roadmap: Mapped[Roadmap] = relationship(back_populates="goals")
    milestones: Mapped[list[Milestone]] = relationship(
        back_populates="goal",
        cascade="all, delete-orphan",
        order_by="Milestone.position",
    )


class Milestone(Base):
    __tablename__ = "milestones"

    milestone_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    goal_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("goals.goal_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    due_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    goal: Mapped[Goal] = relationship(back_populates="milestones")


class SessionRecord(Base):
    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    student_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mentor_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    mentor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    start: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    internal_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_for_family: Mapped[str | None] = mapped_column(Text, nullable=True)

    student: Mapped[Student] = relationship(back_populates="sessions")


class ProgressLog(Base):
    __tablename__ = "progress_logs"

    log_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    student_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    date: Mapped[dt.date] = mapped_column(Date, nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    logged_by: Mapped[str] = mapped_column(String(32), nullable=False)

    student: Mapped[Student] = relationship(back_populates="progress_logs")


class FAQ(Base):
    __tablename__ = "faqs"

    faq_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[dt.date] = mapped_column(Date, nullable=False)
    audience: Mapped[str] = mapped_column(String(32), nullable=False, index=True)


class RescheduleRecord(Base):
    __tablename__ = "reschedule_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("sessions.session_id", ondelete="CASCADE"),
        nullable=False,
    )
    student_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    caller_id: Mapped[str] = mapped_column(String(32), nullable=False)
    caller_role: Mapped[str] = mapped_column(String(16), nullable=False)
    old_start: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False)
    new_start: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False)
    quota_month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False)


class EscalationTask(Base):
    __tablename__ = "escalation_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    student_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
    )
    coach_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("coaches.coach_id"),
        nullable=False,
    )
    caller_id: Mapped[str] = mapped_column(String(32), nullable=False)
    caller_role: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False)


class FeedbackEntry(Base):
    __tablename__ = "feedback_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    feedback_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    student_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
    )
    caller_id: Mapped[str] = mapped_column(String(32), nullable=False)
    caller_role: Mapped[str] = mapped_column(String(16), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False)
