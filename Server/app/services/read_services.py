"""Read-tool services: list_students, get_roadmap, list_sessions, get_progress, search_faqs."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.authz import (
    CallerIdentity,
    authorize_student_access,
    get_allowed_faq_audiences,
    get_authorized_student_ids,
)
from app.core.clock import get_now, parse_iso_date
from app.exceptions.domain import InvalidRequestError, NotFoundError
from app.models.entities import FAQ
from app.repositories import read_repo
from app.schemas.tool_args import (
    GetProgressArgs,
    GetRoadmapArgs,
    ListSessionsArgs,
    ListStudentsArgs,
    SearchFaqsArgs,
)
from app.schemas.tool_outputs import (
    serialize_faq,
    serialize_progress_entry,
    serialize_roadmap,
    serialize_session,
    serialize_student,
)

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "do",
        "does",
        "did",
        "can",
        "could",
        "will",
        "would",
        "should",
        "may",
        "might",
        "i",
        "me",
        "my",
        "we",
        "our",
        "you",
        "your",
        "they",
        "their",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "to",
        "of",
        "in",
        "on",
        "for",
        "with",
        "at",
        "by",
        "from",
        "about",
        "into",
        "during",
        "what",
        "when",
        "where",
        "how",
        "which",
        "who",
        "if",
        "and",
        "or",
        "but",
        "there",
        "get",
        "much",
        "many",
    }
)

_CANONICAL_TOKENS: dict[str, str] = {
    "rescheduling": "reschedule",
    "rescheduled": "reschedule",
    "reschedules": "reschedule",
    "paused": "pause",
    "pausing": "pause",
    "pauses": "pause",
    "missed": "miss",
    "misses": "miss",
    "missing": "miss",
    "cancelled": "cancel",
    "cancelling": "cancel",
    "cancels": "cancel",
    "escalations": "escalation",
    "escalated": "escalate",
    "escalating": "escalate",
    "instalments": "instalment",
    "installments": "instalment",
    "installment": "instalment",
    "applications": "application",
    "certificates": "certificate",
    "workshops": "workshop",
    "mentors": "mentor",
    "coaches": "coach",
    "parents": "parent",
    "students": "student",
    "sessions": "session",
    "refunds": "refund",
    "payments": "payment",
    "minutes": "minute",
    "hours": "hour",
    "holidays": "holiday",
    "colleges": "college",
    "fees": "fee",
}

_SYNONYMS: dict[str, set[str]] = {
    "move": {"reschedule"},
    "postpone": {"reschedule"},
    "shift": {"reschedule"},
    "holiday": {"break", "winter"},
    "vacation": {"break", "winter"},
    "christmas": {"break", "winter"},
    "december": {"30", "december", "winter", "break"},
    "january": {"3", "january", "winter", "break"},
    "duration": {"long", "minute"},
    "length": {"long", "minute"},
    "time": {"long", "hour", "timing"},
    "fee": {"payment", "refund", "discount"},
    "cost": {"payment", "discount"},
    "money": {"refund", "payment"},
    "cancel": {"refund", "miss"},
    "cancellation": {"refund"},
    "brother": {"sibling"},
    "sister": {"sibling"},
    "college": {"university"},
    "uni": {"university"},
    "absent": {"miss"},
    "skip": {"miss"},
    "contact": {"message", "support", "whatsapp", "coach"},
    "reach": {"contact", "message", "support"},
    "escalation": {"sla"},
    "escalate": {"escalation", "sla"},
}


def _normalize_token(token: str) -> str:
    """Normalize common English word variants deterministically for FAQ matching."""
    if token in _CANONICAL_TOKENS:
        return _CANONICAL_TOKENS[token]
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokenize_meaningful(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9]+", text.lower())
    tokens: list[str] = []
    for tok in raw:
        if tok in _STOPWORDS:
            continue
        tokens.append(_normalize_token(tok))
    return tokens


def _normalize_question_key(question: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", question.lower()))


def list_students(
    db: Session,
    caller: CallerIdentity,
    args: ListStudentsArgs,
) -> dict[str, Any]:
    """Return authorized students, optionally filtered case-insensitively by name."""
    authorized_ids = get_authorized_student_ids(db, caller)
    students = read_repo.list_students_by_ids(db, authorized_ids)

    if args.name is not None:
        needle = " ".join(args.name.lower().split())
        students = [s for s in students if needle in s.name.lower()]

    return {"students": [serialize_student(s) for s in students]}


def get_roadmap(
    db: Session,
    caller: CallerIdentity,
    args: GetRoadmapArgs,
) -> dict[str, Any]:
    """Return an authorized student's roadmap or not_found if none exists yet."""
    authorize_student_access(db, caller, args.student_id)
    roadmap = read_repo.get_roadmap_with_tree(db, args.student_id)
    if roadmap is None:
        raise NotFoundError(f"No roadmap exists yet for student '{args.student_id}'.")
    return serialize_roadmap(roadmap)


def list_sessions(
    db: Session,
    caller: CallerIdentity,
    args: ListSessionsArgs,
) -> dict[str, Any]:
    """Return an authorized student's sessions filtered by upcoming/past relative to anchored now."""
    authorize_student_access(db, caller, args.student_id)
    sessions = read_repo.list_student_sessions(db, args.student_id)
    now = get_now()

    if args.status == "upcoming":
        filtered = [s for s in sessions if s.status == "scheduled" and s.start > now]
    elif args.status == "past":
        filtered = [s for s in sessions if s.start <= now or s.status == "completed"]
    else:
        filtered = sessions

    return {"sessions": [serialize_session(s) for s in filtered]}


def get_progress(
    db: Session,
    caller: CallerIdentity,
    args: GetProgressArgs,
) -> dict[str, Any]:
    """Return an authorized student's dated progress entries within an inclusive YYYY-MM-DD range."""
    authorize_student_access(db, caller, args.student_id)

    try:
        from_date = parse_iso_date(args.from_date) if args.from_date is not None else None
        to_date = parse_iso_date(args.to_date) if args.to_date is not None else None
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc

    if from_date is not None and to_date is not None and from_date > to_date:
        raise InvalidRequestError("'from' date must not be after 'to' date.")

    entries = read_repo.list_progress_logs(
        db,
        args.student_id,
        from_date=from_date,
        to_date=to_date,
    )
    return {"entries": [serialize_progress_entry(entry) for entry in entries]}


def _score_faq(faq: FAQ, query_clean: str, query_tokens: list[str]) -> float:
    """Compute relevance score for a candidate FAQ; returns 0.0 when not relevant."""
    if not query_tokens:
        return 0.0

    q_norm = _normalize_question_key(faq.question)
    a_norm = _normalize_question_key(faq.answer)
    q_tokens = set(_tokenize_meaningful(faq.question))
    a_tokens = set(_tokenize_meaningful(faq.answer))
    cat_tokens = {_normalize_token(faq.category.lower())}

    query_phrase = _normalize_question_key(query_clean)
    exact_phrase_match = bool(query_phrase) and (query_phrase in q_norm or query_phrase in a_norm)

    score = 0.0
    matched_count = 0
    matched_in_question = 0

    for tok in query_tokens:
        syn_targets = {_normalize_token(s) for s in _SYNONYMS.get(tok, set())}
        if tok in q_tokens:
            score += 3.0
            matched_count += 1
            matched_in_question += 1
        elif syn_targets & q_tokens:
            score += 2.0
            matched_count += 1
            matched_in_question += 1
        elif tok in a_tokens or tok in cat_tokens:
            score += 1.5
            matched_count += 1
        elif syn_targets & (a_tokens | cat_tokens):
            score += 1.0
            matched_count += 1

    if matched_count == 0 and not exact_phrase_match:
        return 0.0

    unique_query_tokens = len(set(query_tokens))
    # Require stronger evidence for multi-word queries so stray single-word overlap does not pollute.
    if unique_query_tokens >= 2 and not exact_phrase_match:
        if matched_in_question == 0 and matched_count < 2:
            return 0.0

    if exact_phrase_match:
        score += 10.0 if query_phrase in q_norm else 5.0

    coverage = matched_count / len(query_tokens)
    score += coverage * 4.0
    return score


def search_faqs(
    db: Session,
    caller: CallerIdentity,
    args: SearchFaqsArgs,
) -> dict[str, Any]:
    """Search FAQs permitted for caller's role, excluding superseded outdated policies."""
    allowed_audiences = get_allowed_faq_audiences(caller)
    # Ordered newest updated_at first so first entry per normalized question is authoritative.
    raw_faqs = read_repo.list_faqs_for_audiences(db, allowed_audiences)

    latest_faqs: list[FAQ] = []
    seen_questions: set[str] = set()
    for faq in raw_faqs:
        q_key = _normalize_question_key(faq.question)
        if q_key in seen_questions:
            continue
        seen_questions.add(q_key)
        latest_faqs.append(faq)

    query_tokens = _tokenize_meaningful(args.query)
    scored: list[tuple[float, FAQ]] = []
    for faq in latest_faqs:
        score = _score_faq(faq, args.query, query_tokens)
        if score > 0.0:
            scored.append((score, faq))

    scored.sort(key=lambda item: (-item[0], -item[1].updated_at.toordinal(), item[1].faq_id))
    return {"results": [serialize_faq(faq) for _, faq in scored]}
