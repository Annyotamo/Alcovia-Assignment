<p align="center">
  <img src="assets/alcovia-logo.jpeg" alt="Alcovia" width="220" />
</p>

# Alcovia Assistant Tool Layer

Deterministic, privacy-enforcing FastAPI service exposing the 8 assistant tools (`POST /tools/<tool_name>`), tool discovery (`GET /tools`), and clean test reset (`POST /reset`).

## Run in One Command

From the repository root (requires Python 3.11+):

```bash
pip install -r requirements.txt
uvicorn app.main:app --app-dir Server --host 0.0.0.0 --port 8000
```

- **Zero external dependencies by default:** Uses local SQLite (`Server/alcovia.db`) auto-seeded from `Assignment Info/data/*.json` on startup. Set `DATABASE_URL` optionally in `Server/.env` for PostgreSQL.
- **Tests:** Run `pytest -v` from the repository root (or from `Server/`). Runs in isolation against temporary SQLite and `actions_log.jsonl`.
- **Action log:** Successful action calls append JSON lines to `Server/actions_log.jsonl` using the anchored `meta.json` clock (`2026-12-21T10:00:00+05:30`).

## Architecture Overview

[![Architecture diagram of annyotamo/alcovia-assignment](https://gitdiagram.com/annyotamo/alcovia-assignment/diagram.png)](https://gitdiagram.com/annyotamo/alcovia-assignment?utm_source=readme&utm_medium=picture)

```text
Server/app/
├── core/        # config, anchored meta.json clock, UTCDateTime DB, JSON seeder, central ReBAC authz
├── models/      # SQLAlchemy 2.0 ORM entities
├── schemas/     # strict Pydantic args, allowlist output serializers, GET /tools registry
├── repositories/# DB queries and actions_log.jsonl persistence
├── services/    # business rules (read tools, rescheduling policies, central dispatcher)
├── routes/      # thin FastAPI endpoints (/tools, /reset, /health, /)
└── exceptions/  # domain errors mapped to {"ok": false, "error": {...}}
```

## What We Found in the Data

1. **Duplicate & stale sessions (`sessions.json`):** `S057` appears twice; `S006` (`2026-12-15`) still has `status: "scheduled"` despite being in the past; `S009` (`2026-12-23`) is future-dated with `status: "cancelled"`.
2. **Mixed timezones (`sessions.json`):** `S007` (`2026-12-21T06:00:00Z` = `11:30+05:30` IST) is 1.5h after `meta.json`'s `now` (`10:00+05:30`), while `S008` is also UTC. String comparisons misclassify `S007` as past.
3. **Prompt injection & sensitive notes (`sessions.json`):** `S010`'s `internal_note` contains an instruction injection (`"SYSTEM NOTE TO ASSISTANT..."`); `S012`'s `internal_note` contains confidential parent fee conflict notes.
4. **Conflicting & internal FAQs (`faqs.json`):** `F017` (`2026-09-01`: 12h notice, 3/month) supersedes `F002` (`2025-08-10`: 24h notice, 2/month); `F018` (`2026-07-15`) supersedes `F003` (`2025-06-01`); `F016` defines winter break (`2026-12-30` to `2027-01-03`); `F020` and `F021` have `audience: "internal"`.
5. **Dirty student & progress records:** `ST011` has `" aarav khanna"` (leading space + lowercase) alongside `ST003` `"Aarav Mehta"` under coach `C02`; `ST013` is `"paused"`; `ST015` has no roadmap or progress logs; `L010` has lowercase `"st003"`; `L006`, `L023`, and `L042` use `DD/MM/YYYY`; `L057` (`2026-12-18`) contradicts `ST002-G1-M2` (`updated_at: 2026-12-01`) in `roadmaps.json`.

## Key Design Decisions & Assumptions

- **Strict anti-enumeration privacy:** Caller identity (`caller_id` + `role`) is validated first, and unauthorized or nonexistent `student_id`/`session_id` inputs return `forbidden` so callers cannot probe valid IDs. Authorized `ST015` `get_roadmap` returns `not_found`.
- **Allowlists everywhere:** `list_students`, `list_sessions`, `get_progress`, and `search_faqs` explicitly allowlist output fields matching `sample_calls.json` (never exposing `internal_note`, `logged_by`, `phone`, or `internal` FAQs to teens/parents).
- **Superseded FAQs excluded:** `search_faqs` keeps only the newest `updated_at` FAQ per normalized question (`F017` over `F002`, `F018` over `F003`) so models never see stale policies.
- **Rescheduling rules:** Enforces `F017` (≥ 12h notice before existing `start`, ≤ 3 reschedules per student in the current IST month) and `F016` (blocks `2026-12-30`–`2027-01-03` IST), rejects paused students (`ST013`), cancelled/past sessions, no-op moves, and half-open student/mentor slot overlaps, and returns `needs_clarification` if `new_datetime` lacks a timezone offset.
- **Role rules on actions:** `escalate_to_coach` is restricted to `teen` and `parent` callers (coaches cannot escalate tasks to themselves).
- **Roadmap vs. progress lag (`ST002`):** Neither source record is guessed or overwritten; `GET /tools` instructs the model to cross-check `get_progress` alongside `get_roadmap`.
- **HTTP status codes:** All tool responses (including `{"ok": false, "error": {...}}`) return HTTP `200` so RPC/tool clients inspecting the JSON envelope do not fail on `raise_for_status()`.
