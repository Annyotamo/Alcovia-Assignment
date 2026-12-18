"""Tests for actions, reset restoration, GET /tools schemas, config, and error envelopes."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import _normalize_database_url, DEFAULT_SQLITE_URL
from app.core.database import UTCDateTime


def test_escalate_to_coach_and_log_feedback_rules(
    client: TestClient,
    actions_log_path: Path,
) -> None:
    # Coach cannot escalate a task to themselves.
    coach_esc = client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "C01",
            "role": "coach",
            "args": {"student_id": "ST001", "reason": "check", "summary": "Self task"},
        },
    ).json()
    assert coach_esc["ok"] is False
    assert coach_esc["error"]["code"] == "invalid_request"

    # Teen can escalate to their coach -> deterministic ID T-0001.
    teen_esc = client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "reason": "pause", "summary": "Exams next week."},
        },
    ).json()
    assert teen_esc == {
        "ok": True,
        "data": {"task": {"task_id": "T-0001", "student_id": "ST001", "coach_id": "C01", "reason": "pause"}},
    }

    # Coach can log feedback on an assigned student -> FB-0001, second call -> FB-0002.
    fb = client.post(
        "/tools/log_feedback",
        json={
            "caller_id": "C01",
            "role": "coach",
            "args": {"student_id": "ST001", "text": "Great presentation skills."},
        },
    ).json()
    assert fb == {
        "ok": True,
        "data": {"feedback": {"feedback_id": "FB-0001", "student_id": "ST001"}},
    }

    fb2 = client.post(
        "/tools/log_feedback",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "text": "Helpful mentor session."},
        },
    ).json()
    assert fb2 == {
        "ok": True,
        "data": {"feedback": {"feedback_id": "FB-0002", "student_id": "ST001"}},
    }

    lines = [json.loads(line) for line in actions_log_path.read_text(encoding="utf-8").splitlines() if line]
    assert len(lines) == 3
    assert [entry["tool"] for entry in lines] == ["escalate_to_coach", "log_feedback", "log_feedback"]


def test_reset_restores_dataset_counters_and_clears_action_log(
    client: TestClient,
    actions_log_path: Path,
) -> None:
    # Mutate state via reschedule + escalation.
    r1 = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"},
        },
    ).json()
    assert r1["ok"] is True

    r2 = client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "P009",
            "role": "parent",
            "args": {"student_id": "ST009", "reason": "mentor_change", "summary": "Clash"},
        },
    ).json()
    assert r2["data"]["task"]["task_id"] == "T-0001"
    assert actions_log_path.read_text(encoding="utf-8").strip() != ""

    # Reset everything.
    reset_resp = client.post("/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json() == {"ok": True, "data": {"status": "reset"}}
    assert actions_log_path.read_text(encoding="utf-8") == ""

    # S005 is back at its original start time.
    sessions = client.post(
        "/tools/list_sessions",
        json={"caller_id": "P014", "role": "parent", "args": {"student_id": "ST014", "status": "upcoming"}},
    ).json()["data"]["sessions"]
    s005 = next(s for s in sessions if s["session_id"] == "S005")
    assert s005["start"] == "2026-12-29T16:30:00+05:30"

    # Task ID counter restarts at T-0001.
    r3 = client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "P009",
            "role": "parent",
            "args": {"student_id": "ST009", "reason": "mentor_change", "summary": "Retry"},
        },
    ).json()
    assert r3["data"]["task"]["task_id"] == "T-0001"


def test_get_tools_metadata_and_error_envelopes(client: TestClient) -> None:
    tools_resp = client.get("/tools")
    assert tools_resp.status_code == 200
    tools = tools_resp.json()
    assert isinstance(tools, list)
    assert len(tools) == 8

    by_name = {t["name"]: t for t in tools}
    assert set(by_name.keys()) == {
        "list_students",
        "get_roadmap",
        "list_sessions",
        "get_progress",
        "search_faqs",
        "reschedule_session",
        "escalate_to_coach",
        "log_feedback",
    }
    # Verify get_progress schema uses 'from' / 'to' aliases and additionalProperties: false.
    gp_schema = by_name["get_progress"]["parameters"]
    assert "from" in gp_schema["properties"]
    assert "to" in gp_schema["properties"]
    assert gp_schema["additionalProperties"] is False

    # Unknown tool path returns exact JSON error envelope.
    unknown_tool = client.post(
        "/tools/does_not_exist",
        json={"caller_id": "ST001", "role": "teen", "args": {}},
    )
    assert unknown_tool.status_code == 200
    assert unknown_tool.json()["ok"] is False
    assert unknown_tool.json()["error"]["code"] == "not_found"

    # Extra arg key inside args returns exact invalid_request envelope (not 500 or detail).
    extra_arg = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST001", "hack": True}},
    )
    assert extra_arg.status_code == 200
    assert extra_arg.json()["ok"] is False
    assert extra_arg.json()["error"]["code"] == "invalid_request"

    # Malformed JSON body returns exact invalid_request envelope.
    malformed = client.post(
        "/tools/list_students",
        content="{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert malformed.status_code == 200
    assert malformed.json()["ok"] is False
    assert malformed.json()["error"]["code"] == "invalid_request"


def test_blank_database_url_fallback_and_utc_datetime_rejects_naive() -> None:
    assert _normalize_database_url("") == DEFAULT_SQLITE_URL
    assert _normalize_database_url("   ") == DEFAULT_SQLITE_URL
    assert _normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"

    col_type = UTCDateTime()
    with pytest.raises(ValueError):
        col_type.process_bind_param(datetime(2026, 12, 21, 10, 0, 0), None)
