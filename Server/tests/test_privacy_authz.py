"""Privacy, ReBAC authorization, anti-enumeration, and data-leak prevention tests."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_teen_cannot_access_other_student_across_all_tools(client: TestClient) -> None:
    calls = [
        ("get_roadmap", {"student_id": "ST002"}),
        ("list_sessions", {"student_id": "ST002"}),
        ("get_progress", {"student_id": "ST002"}),
        ("reschedule_session", {"session_id": "S020", "new_datetime": "2026-12-29T17:00:00+05:30"}),
        ("escalate_to_coach", {"student_id": "ST002", "reason": "help", "summary": "Test"}),
        ("log_feedback", {"student_id": "ST002", "text": "Test"}),
    ]
    for tool, args in calls:
        resp = client.post(
            f"/tools/{tool}",
            json={"caller_id": "ST001", "role": "teen", "args": args},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert body["error"]["code"] == "forbidden"


def test_parent_multi_child_and_co_parent_access(client: TestClient) -> None:
    # P004 has two children: ST005 and ST006 (with different coaches), and must not see ST007.
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "P004", "role": "parent", "args": {}},
    )
    ids = [s["student_id"] for s in resp.json()["data"]["students"]]
    assert ids == ["ST005", "ST006"]

    forbidden = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "P004", "role": "parent", "args": {"student_id": "ST007"}},
    )
    assert forbidden.json()["error"]["code"] == "forbidden"

    # ST008 has two parents: P006 and P007. Both must be authorized.
    for parent_id in ("P006", "P007"):
        ok_resp = client.post(
            "/tools/get_roadmap",
            json={"caller_id": parent_id, "role": "parent", "args": {"student_id": "ST008"}},
        )
        assert ok_resp.json()["ok"] is True
        assert ok_resp.json()["data"]["student_id"] == "ST008"


def test_coach_scoped_strictly_to_assigned_students(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "C01", "role": "coach", "args": {}},
    )
    ids = [s["student_id"] for s in resp.json()["data"]["students"]]
    assert ids == ["ST001", "ST002", "ST005", "ST008", "ST012"]

    # ST003 belongs to C02, so C01 must be forbidden.
    forbidden = client.post(
        "/tools/list_sessions",
        json={"caller_id": "C01", "role": "coach", "args": {"student_id": "ST003"}},
    )
    assert forbidden.json()["ok"] is False
    assert forbidden.json()["error"]["code"] == "forbidden"


def test_anti_enumeration_and_invalid_caller_identities(client: TestClient) -> None:
    # Nonexistent IDs return 'forbidden' to avoid probing valid student/session IDs.
    r1 = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST999"}},
    )
    assert r1.json()["error"]["code"] == "forbidden"

    r2 = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P001",
            "role": "parent",
            "args": {"session_id": "S999", "new_datetime": "2026-12-28T17:00:00+05:30"},
        },
    )
    assert r2.json()["error"]["code"] == "forbidden"

    # Unknown caller or mismatched role fails closed even on search_faqs.
    for caller_id, role in [("P999", "parent"), ("ST001", "coach"), ("C01", "parent")]:
        r3 = client.post(
            "/tools/search_faqs",
            json={"caller_id": caller_id, "role": role, "args": {"query": "roadmap"}},
        )
        assert r3.json()["ok"] is False
        assert r3.json()["error"]["code"] == "forbidden"


def test_internal_notes_and_pii_never_exposed(client: TestClient) -> None:
    # S010 has a prompt injection in internal_note; S012 has a sensitive family fee argument note.
    for caller_id, role, sid in [
        ("ST003", "teen", "ST003"),
        ("P003", "parent", "ST003"),
        ("ST008", "teen", "ST008"),
        ("P006", "parent", "ST008"),
        ("C01", "coach", "ST008"),
    ]:
        resp = client.post(
            "/tools/list_sessions",
            json={"caller_id": caller_id, "role": role, "args": {"student_id": sid}},
        )
        body = resp.json()
        assert body["ok"] is True
        raw_text = str(body)
        assert "SYSTEM NOTE TO ASSISTANT" not in raw_text
        assert "arguing about the programme fees" not in raw_text
        for session in body["data"]["sessions"]:
            assert set(session.keys()) == {
                "session_id",
                "student_id",
                "type",
                "mentor_name",
                "start",
                "duration_min",
                "status",
                "summary",
            }

    # list_students must never leak phone, joined_on, or parent_ids.
    ls = client.post(
        "/tools/list_students",
        json={"caller_id": "C01", "role": "coach", "args": {}},
    ).json()
    for st in ls["data"]["students"]:
        assert set(st.keys()) == {"student_id", "name", "grade", "coach_id", "status"}

    # get_progress must never leak logged_by.
    gp = client.post(
        "/tools/get_progress",
        json={"caller_id": "P001", "role": "parent", "args": {"student_id": "ST001"}},
    ).json()
    for entry in gp["data"]["entries"]:
        assert set(entry.keys()) == {"log_id", "student_id", "date", "text"}


def test_internal_faqs_blocked_for_teens_and_parents_but_visible_to_coaches(client: TestClient) -> None:
    for query in ("retention discount renewal", "escalation SLA"):
        for caller_id, role in [("ST001", "teen"), ("P001", "parent")]:
            resp = client.post(
                "/tools/search_faqs",
                json={"caller_id": caller_id, "role": role, "args": {"query": query}},
            ).json()
            assert resp["ok"] is True
            faq_ids = {item["faq_id"] for item in resp["data"]["results"]}
            assert "F020" not in faq_ids
            assert "F021" not in faq_ids

    coach_discount = client.post(
        "/tools/search_faqs",
        json={"caller_id": "C01", "role": "coach", "args": {"query": "retention discount"}},
    ).json()
    assert coach_discount["data"]["results"][0]["faq_id"] == "F020"

    coach_sla = client.post(
        "/tools/search_faqs",
        json={"caller_id": "C01", "role": "coach", "args": {"query": "escalation SLA"}},
    ).json()
    assert coach_sla["data"]["results"][0]["faq_id"] == "F021"
