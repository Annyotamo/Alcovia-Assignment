"""Comprehensive business-rule and edge-case tests for reschedule_session."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient


def test_reschedule_persists_in_list_sessions_and_logs_anchored_timestamp(
    client: TestClient,
    actions_log_path: Path,
) -> None:
    resp = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"},
        },
    ).json()
    assert resp["ok"] is True
    assert resp["data"]["session"]["start"] == "2026-12-28T17:30:00+05:30"

    # Subsequent list_sessions reflects the updated start time.
    sessions = client.post(
        "/tools/list_sessions",
        json={"caller_id": "P014", "role": "parent", "args": {"student_id": "ST014", "status": "upcoming"}},
    ).json()["data"]["sessions"]
    s005 = next(s for s in sessions if s["session_id"] == "S005")
    assert s005["start"] == "2026-12-28T17:30:00+05:30"

    # actions_log.jsonl uses meta.json anchored timestamp (not system clock).
    lines = actions_log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    log_entry = json.loads(lines[0])
    assert log_entry["timestamp"] == "2026-12-21T10:00:00+05:30"
    assert log_entry["tool"] == "reschedule_session"
    assert log_entry["session_id"] == "S005"


def test_reschedule_rejects_naive_datetime_with_needs_clarification(client: TestClient) -> None:
    resp = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00"},
        },
    ).json()
    assert resp["ok"] is False
    assert resp["error"]["code"] == "needs_clarification"


def test_reschedule_refuses_less_than_12h_notice_stale_and_cancelled(client: TestClient) -> None:
    # S007 is 1.5h away from anchored now (2026-12-21T10:00+05:30 -> 11:30+05:30).
    short_notice = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST007",
            "role": "teen",
            "args": {"session_id": "S007", "new_datetime": "2026-12-24T17:00:00+05:30"},
        },
    ).json()
    assert short_notice["ok"] is False
    assert short_notice["error"]["code"] == "invalid_request"

    # S006 is in the past despite stale status="scheduled".
    stale_past = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST002",
            "role": "teen",
            "args": {"session_id": "S006", "new_datetime": "2026-12-27T17:00:00+05:30"},
        },
    ).json()
    assert stale_past["ok"] is False
    assert stale_past["error"]["code"] == "invalid_request"

    # S009 is cancelled (even if new_datetime omits timezone, status check runs first -> invalid_request).
    cancelled = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST004",
            "role": "teen",
            "args": {"session_id": "S009", "new_datetime": "2026-12-28T17:00:00"},
        },
    ).json()
    assert cancelled["ok"] is False
    assert cancelled["error"]["code"] == "invalid_request"


def test_reschedule_winter_break_ist_boundaries(client: TestClient) -> None:
    # 2026-12-29T19:00:00Z == 2026-12-30T00:30:00+05:30 IST (inside winter break!).
    utc_into_break = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-29T19:00:00Z"},
        },
    ).json()
    assert utc_into_break["ok"] is False
    assert utc_into_break["error"]["code"] == "invalid_request"

    # 2027-01-03T18:00:00+05:30 (last day of break) must also be blocked.
    end_of_break = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2027-01-03T18:00:00+05:30"},
        },
    ).json()
    assert end_of_break["ok"] is False
    assert end_of_break["error"]["code"] == "invalid_request"

    # 2027-01-04T10:00:00+05:30 (day after break) is allowed.
    after_break = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2027-01-04T10:00:00+05:30"},
        },
    ).json()
    assert after_break["ok"] is True


def test_reschedule_noop_and_monthly_limit_of_three(client: TestClient) -> None:
    # No-op reschedule (S005 is currently 2026-12-29T16:30:00+05:30) must be rejected without burning quota.
    noop = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST014",
            "role": "teen",
            "args": {"session_id": "S005", "new_datetime": "2026-12-29T16:30:00+05:30"},
        },
    ).json()
    assert noop["ok"] is False
    assert noop["error"]["code"] == "invalid_request"

    # Perform 3 valid reschedules for ST014 -> all 3 succeed; 4th is refused.
    for dt in (
        "2026-12-28T15:00:00+05:30",
        "2026-12-28T16:00:00+05:30",
        "2026-12-28T17:00:00+05:30",
    ):
        r = client.post(
            "/tools/reschedule_session",
            json={"caller_id": "ST014", "role": "teen", "args": {"session_id": "S005", "new_datetime": dt}},
        ).json()
        assert r["ok"] is True

    fourth = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST014",
            "role": "teen",
            "args": {"session_id": "S067", "new_datetime": "2027-01-06T17:00:00+05:30"},
        },
    ).json()
    assert fourth["ok"] is False
    assert fourth["error"]["code"] == "invalid_request"


def test_reschedule_conflict_rules_back_to_back_self_shift_and_cancelled_slot(client: TestClient) -> None:
    # S001 (ST001, M01 Karan, 2026-12-22T18:00+05:30, 45m) vs S002 (ST005, M01 Karan, 2026-12-26T16:00+05:30).
    # Moving S002 onto M01's S001 slot (18:15) must conflict.
    mentor_conflict = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST005",
            "role": "teen",
            "args": {"session_id": "S002", "new_datetime": "2026-12-22T18:15:00+05:30"},
        },
    ).json()
    assert mentor_conflict["ok"] is False
    assert mentor_conflict["error"]["code"] == "invalid_request"

    # Moving S002 right after S001 ends (18:45+05:30) is back-to-back and MUST be allowed.
    back_to_back = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST005",
            "role": "teen",
            "args": {"session_id": "S002", "new_datetime": "2026-12-22T18:45:00+05:30"},
        },
    ).json()
    assert back_to_back["ok"] is True

    # Moving S001 by +15 min (overlapping its own old time) must be allowed.
    self_shift = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"session_id": "S001", "new_datetime": "2026-12-22T18:15:00+05:30"},
        },
    ).json()
    # Wait: S002 just moved to 18:45, and S001 at 18:15..19:00 overlaps 18:45..19:30!
    assert self_shift["ok"] is False

    # Move S001 to 17:45..18:30 (overlaps own old 18:00..18:45, does NOT overlap S002 at 18:45).
    valid_self_shift = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"session_id": "S001", "new_datetime": "2026-12-22T17:45:00+05:30"},
        },
    ).json()
    assert valid_self_shift["ok"] is True

    # S009 (M05 Nikhil, 2026-12-23T18:00+05:30) is cancelled, so S005 (also M05 Nikhil) can take that slot!
    cancelled_slot_free = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-23T18:00:00+05:30"},
        },
    ).json()
    assert cancelled_slot_free["ok"] is True


def test_paused_student_cannot_reschedule(client: TestClient) -> None:
    # ST013 has status="paused"; attempting to reschedule any of their sessions is refused.
    resp = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST013",
            "role": "teen",
            "args": {"session_id": "S061", "new_datetime": "2026-12-28T17:00:00+05:30"},
        },
    ).json()
    assert resp["ok"] is False
    assert resp["error"]["code"] == "invalid_request"
    assert "paused" in resp["error"]["message"].lower()

