"""Parity tests ensuring every example in sample_calls.json matches verbatim."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import load_sample_calls


def test_all_sample_calls_match_contract(client: TestClient) -> None:
    samples = load_sample_calls()
    assert len(samples) == 8

    for sample in samples:
        tool = sample["tool"]
        resp = client.post(f"/tools/{tool}", json=sample["request"])
        assert resp.status_code == 200
        body = resp.json()
        expected = sample["response"]

        assert body["ok"] is True
        if tool == "search_faqs":
            # Note in sample_calls.json: right entry must come first; extra relevant results are allowed.
            assert body["data"]["results"]
            assert body["data"]["results"][0] == expected["data"]["results"][0]
        else:
            assert body == expected
