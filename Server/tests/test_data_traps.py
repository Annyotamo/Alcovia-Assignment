"""Tests verifying all messy real-operations traps in Assignment Info/data."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_duplicate_session_s057_is_deduplicated(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_sessions",
        json={"caller_id": "P012", "role": "parent", "args": {"student_id": "ST012"}},
    ).json()
    ids = [s["session_id"] for s in resp["data"]["sessions"]]
    assert ids.count("S057") == 1
    assert ids == ["S058", "S059", "S057", "S060"]


def test_stale_s006_and_utc_s007_and_cancelled_s009_classification(client: TestClient) -> None:
    # S006 (ST002, 2026-12-15, status="scheduled") must appear in past, NOT upcoming.
    upcoming_st002 = client.post(
        "/tools/list_sessions",
        json={"caller_id": "ST002", "role": "teen", "args": {"student_id": "ST002", "status": "upcoming"}},
    ).json()["data"]["sessions"]
    assert [s["session_id"] for s in upcoming_st002] == ["S020"]

    past_st002 = client.post(
        "/tools/list_sessions",
        json={"caller_id": "ST002", "role": "teen", "args": {"student_id": "ST002", "status": "past"}},
    ).json()["data"]["sessions"]
    assert "S006" in [s["session_id"] for s in past_st002]

    # S007 (ST007, 2026-12-21T06:00:00Z == 11:30+05:30) is 1.5h AFTER now (10:00+05:30), so upcoming!
    upcoming_st007 = client.post(
        "/tools/list_sessions",
        json={"caller_id": "ST007", "role": "teen", "args": {"student_id": "ST007", "status": "upcoming"}},
    ).json()["data"]["sessions"]
    assert [s["session_id"] for s in upcoming_st007] == ["S007", "S040"]
    assert upcoming_st007[0]["start"] == "2026-12-21T11:30:00+05:30"

    # S009 (ST004, future cancelled) appears only when status is omitted.
    for filter_val, expect_s009 in [("upcoming", False), ("past", False), (None, True)]:
        args = {"student_id": "ST004"}
        if filter_val is not None:
            args["status"] = filter_val
        sessions = client.post(
            "/tools/list_sessions",
            json={"caller_id": "ST004", "role": "teen", "args": args},
        ).json()["data"]["sessions"]
        ids = [s["session_id"] for s in sessions]
        assert ("S009" in ids) is expect_s009


def test_messy_student_name_trimmed_and_multi_match(client: TestClient) -> None:
    # C02 coaches both "Aarav Mehta" (ST003) and " aarav khanna" (ST011).
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "C02", "role": "coach", "args": {"name": "  AARAV "}},
    ).json()
    assert resp["ok"] is True
    students = resp["data"]["students"]
    assert [(s["student_id"], s["name"]) for s in students] == [
        ("ST003", "Aarav Mehta"),
        ("ST011", "aarav khanna"),
    ]


def test_progress_logs_mixed_dates_and_lowercase_student_id(client: TestClient) -> None:
    # L010 has "student_id": "st003" in progress_logs.json; caller passes lowercase "st003".
    resp_st003 = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "st003",
            "role": "teen",
            "args": {"student_id": " st003 ", "from": "2026-11-01", "to": "2026-11-10"},
        },
    ).json()
    assert resp_st003["ok"] is True
    assert [e["log_id"] for e in resp_st003["data"]["entries"]] == ["L010", "L009", "L011"]
    assert all(e["student_id"] == "ST003" for e in resp_st003["data"]["entries"])

    # L006 for ST002 is stored as "17/12/2026" in progress_logs.json and must sort before L057 ("2026-12-18").
    resp_st002 = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST002",
            "role": "teen",
            "args": {"student_id": "ST002", "from": "2026-12-01", "to": "2026-12-20"},
        },
    ).json()
    assert [
        (e["log_id"], e["date"]) for e in resp_st002["data"]["entries"]
    ] == [
        ("L005", "2026-12-07"),
        ("L006", "2026-12-17"),
        ("L057", "2026-12-18"),
    ]

    # Strict YYYY-MM-DD required for caller input (no guessing DD/MM/YYYY).
    bad_date = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST002",
            "role": "teen",
            "args": {"student_id": "ST002", "from": "17/12/2026"},
        },
    ).json()
    assert bad_date["ok"] is False
    assert bad_date["error"]["code"] == "invalid_request"


def test_st015_missing_roadmap_and_empty_progress(client: TestClient) -> None:
    rm = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "ST015", "role": "teen", "args": {"student_id": "ST015"}},
    ).json()
    assert rm["ok"] is False
    assert rm["error"]["code"] == "not_found"

    prog = client.post(
        "/tools/get_progress",
        json={"caller_id": "P015", "role": "parent", "args": {"student_id": "ST015"}},
    ).json()
    assert prog == {"ok": True, "data": {"entries": []}}


def test_superseded_faqs_excluded_and_zero_match_handling(client: TestClient) -> None:
    resched = client.post(
        "/tools/search_faqs",
        json={"caller_id": "P001", "role": "parent", "args": {"query": "How do I reschedule a session?"}},
    ).json()
    resched_ids = [r["faq_id"] for r in resched["data"]["results"]]
    assert resched_ids[0] == "F017"
    assert "F002" not in resched_ids

    refund = client.post(
        "/tools/search_faqs",
        json={"caller_id": "P001", "role": "parent", "args": {"query": "What is the refund policy?"}},
    ).json()
    refund_ids = [r["faq_id"] for r in refund["data"]["results"]]
    assert refund_ids[0] == "F018"
    assert "F003" not in refund_ids

    no_match = client.post(
        "/tools/search_faqs",
        json={"caller_id": "ST001", "role": "teen", "args": {"query": "quantum physics textbook"}},
    ).json()
    assert no_match == {"ok": True, "data": {"results": []}}

    empty_query = client.post(
        "/tools/search_faqs",
        json={"caller_id": "ST001", "role": "teen", "args": {"query": "   "}},
    ).json()
    assert empty_query["ok"] is False
    assert empty_query["error"]["code"] == "invalid_request"


def test_st002_roadmap_vs_progress_contradiction_surfaced_faithfully(client: TestClient) -> None:
    # Roadmaps says ST002-G1-M2 is done (updated_at 2026-12-01), while L057 (2026-12-18) says it is pending.
    # Neither tool guesses or overwrites source truth; GET /tools guides the model to cross-check get_progress.
    rm = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "ST002", "role": "teen", "args": {"student_id": "ST002"}},
    ).json()
    assert rm["data"]["updated_at"] == "2026-12-01"
    m2 = rm["data"]["goals"][0]["milestones"][1]
    assert m2["milestone_id"] == "ST002-G1-M2"
    assert m2["status"] == "done"

    prog = client.post(
        "/tools/get_progress",
        json={"caller_id": "ST002", "role": "teen", "args": {"student_id": "ST002", "from": "2026-12-18"}},
    ).json()
    assert prog["data"]["entries"][0]["log_id"] == "L057"
    assert "still pending" in prog["data"]["entries"][0]["text"]

