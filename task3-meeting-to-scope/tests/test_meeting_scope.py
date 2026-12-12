from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TASK3_DIR = Path(__file__).resolve().parents[1]
if str(TASK3_DIR) not in sys.path:
    sys.path.insert(0, str(TASK3_DIR))

from agents.transcript_analyst import chunk_transcript
from app.config import settings
from app.main import app, run_pipeline_for_transcript, seed_projects_if_empty
from db.database import init_db


@pytest.fixture()
def isolated_scope_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_scope.db"
    monkeypatch.setattr(settings, "scope_db_path", str(db_file))
    init_db(str(db_file))
    seed_projects_if_empty(str(db_file))
    return str(db_file)


def test_long_transcript_chunking_preserves_speakers():
    long_text = "\n".join(f"[{i:02d}:00] Speaker: Requirement line {i} " + ("x" * 180) for i in range(18))
    chunks = chunk_transcript(long_text, max_chars=900, overlap_lines=2)
    assert len(chunks) >= 3
    assert "Speaker:" in chunks[0]


def test_pipeline_baseline_approval_gate_and_followup_scope_diff(isolated_scope_db):
    client = TestClient(app)

    # 1. Generate Meeting A scope (Task 1 offline -> needs_clarification, still builds SOW & estimates)
    v1 = asyncio.run(
        run_pipeline_for_transcript(
            project_id="PRJ-001",
            transcript_id="TR-A",
            kb_base_url="http://127.0.0.1:59999",
            db_path=isolated_scope_db,
        )
    )
    assert v1["version_number"] == 1
    assert v1["approval_status"] == "pending_approval"
    assert len(v1["requirements"]) >= 4

    # 2. Sending unapproved proposal must return HTTP 409
    blocked = client.post(f"/projects/PRJ-001/send?version_id={v1['version_id']}")
    assert blocked.status_code == 409

    # 3. Approve Meeting A as baseline v1
    appr = client.post(
        "/projects/PRJ-001/approve",
        json={"version_id": v1["version_id"], "reviewer": "Tech Lead", "notes": "Baseline approved"},
    )
    assert appr.status_code == 200
    assert appr.json()["approved_baseline_version"] == 1

    # Now sending v1 succeeds
    sent = client.post(f"/projects/PRJ-001/send?version_id={v1['version_id']}")
    assert sent.status_code == 200
    assert sent.json()["sent"] is True

    # 4. Process Meeting C follow-up and verify baseline diff + out-of-scope flags
    v2 = asyncio.run(
        run_pipeline_for_transcript(
            project_id="PRJ-001",
            transcript_id="TR-C",
            kb_base_url="http://127.0.0.1:59999",
            db_path=isolated_scope_db,
        )
    )
    diff = v2["scope_diff"]
    assert diff is not None
    assert diff["compared_against_baseline_version"] == 1
    added_keys = {r["canonical_key"] for r in diff["added"]}
    removed_keys = {r["canonical_key"] for r in diff["removed"]}
    mod_keys = {r["canonical_key"] for r in diff["modified"]}
    oos_keys = {r["canonical_key"] for r in diff["out_of_scope_flagged"]}

    assert "saved_search_alerts" in added_keys
    assert "search_custom_facets" in removed_keys
    assert "mobile_bottom_sheet" in mod_keys
    assert "deadline_acceleration" in oos_keys


def test_unseen_transcript_general_nlp_extraction_and_routing():
    from agents.transcript_analyst import analyze_transcript

    unseen = """[00:00] Consultant: What are your priorities for Phase 2?
[00:25] Elena (Client): We must integrate Okta SAML single sign-on for enterprise members, and we want bulk CSV listing import for 10,000 providers.
[01:15] Elena (Client): Also, maybe add a dark mode theme toggle for member dashboards."""

    res = asyncio.run(analyze_transcript(unseen, is_followup=False, model_override="auto"))
    descs = [r["description"].lower() for r in res["requirements"]]
    assert any("okta" in d for d in descs)
    assert any("csv" in d for d in descs)
    assert any("dark mode" in d and r["status"] == "unclear" for r, d in zip(res["requirements"], descs))
    assert res["routing_reason"]
