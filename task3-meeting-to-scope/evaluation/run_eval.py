from __future__ import annotations

import asyncio
import csv
import json
import sys
import time
from pathlib import Path

TASK3_DIR = Path(__file__).resolve().parents[1]
if str(TASK3_DIR) not in sys.path:
    sys.path.insert(0, str(TASK3_DIR))

from agents.estimation_agent import estimate_tasks
from agents.feasibility_agent import check_requirements_feasibility
from agents.proposal_agent import generate_proposal
from agents.scope_agent import generate_scope_of_work
from agents.transcript_analyst import analyze_transcript
from app.config import settings
from scope_diff.comparator import compare_against_baseline
from transcripts.seed_transcripts import SEED_MEETINGS


UNSEEN_TRANSCRIPT_1 = """[00:00] Alex (Consultant): What else does your member portal need for Q1?
[00:35] Priya (Client): We must integrate Okta SAML single sign-on for enterprise members, and we want bulk CSV listing import for 10,000 providers.
[01:50] Priya (Client): Also, maybe add a dark mode theme toggle for logged-in dashboards if budget permits."""

EVAL_CASES = [
    {"id": "SC-001", "kind": "extraction", "transcript": SEED_MEETINGS[0]["raw_text"], "is_followup": False, "expect_key": "search_core_filters"},
    {"id": "SC-002", "kind": "extraction", "transcript": SEED_MEETINGS[0]["raw_text"], "is_followup": False, "expect_key": "search_custom_facets"},
    {"id": "SC-003", "kind": "extraction", "transcript": SEED_MEETINGS[0]["raw_text"], "is_followup": False, "expect_key": "search_ai_semantic"},
    {"id": "SC-004", "kind": "extraction", "transcript": SEED_MEETINGS[0]["raw_text"], "is_followup": False, "expect_key": "mobile_drawer_builtin"},
    {"id": "SC-005", "kind": "extraction", "transcript": SEED_MEETINGS[0]["raw_text"], "is_followup": False, "expect_key": "mobile_sticky_logo"},
    {"id": "SC-006", "kind": "uncertainty", "transcript": SEED_MEETINGS[0]["raw_text"], "is_followup": False, "expect_unclear_key": "search_ai_semantic"},
    {"id": "SC-007", "kind": "extraction", "transcript": SEED_MEETINGS[1]["raw_text"], "is_followup": False, "expect_key": "stripe_live_checkout"},
    {"id": "SC-008", "kind": "extraction", "transcript": SEED_MEETINGS[1]["raw_text"], "is_followup": False, "expect_key": "order_email_templates"},
    {"id": "SC-009", "kind": "extraction", "transcript": SEED_MEETINGS[1]["raw_text"], "is_followup": False, "expect_key": "stripe_connect_splits"},
    {"id": "SC-010", "kind": "extraction", "transcript": SEED_MEETINGS[1]["raw_text"], "is_followup": False, "expect_key": "twilio_sms_alerts"},
    {"id": "SC-011", "kind": "extraction", "transcript": SEED_MEETINGS[1]["raw_text"], "is_followup": False, "expect_key": "webhook_accounting_sync"},
    {"id": "SC-012", "kind": "followup_removal", "transcript": SEED_MEETINGS[2]["raw_text"], "is_followup": True, "forbid_key": "search_custom_facets"},
    {"id": "SC-013", "kind": "followup_addition", "transcript": SEED_MEETINGS[2]["raw_text"], "is_followup": True, "expect_key": "saved_search_alerts"},
    {"id": "SC-014", "kind": "followup_modification", "transcript": SEED_MEETINGS[2]["raw_text"], "is_followup": True, "expect_key": "mobile_bottom_sheet"},
    {"id": "SC-015", "kind": "diff_added", "check": "saved_search_alerts"},
    {"id": "SC-016", "kind": "diff_removed", "check": "search_custom_facets"},
    {"id": "SC-017", "kind": "diff_modified", "check": "mobile_bottom_sheet"},
    {"id": "SC-018", "kind": "diff_oos_deadline", "check": "deadline_acceleration"},
    {"id": "SC-019", "kind": "sow_sections", "check": "10_sections"},
    {"id": "SC-020", "kind": "estimate_bounds", "check": "low_le_likely_le_high"},
    {"id": "SC-021", "kind": "proposal_approval_flag", "check": "approval_required_before_send"},
    {"id": "SC-022", "kind": "unseen_extraction", "transcript": UNSEEN_TRANSCRIPT_1, "expect_substr": "okta"},
    {"id": "SC-023", "kind": "unseen_extraction", "transcript": UNSEEN_TRANSCRIPT_1, "expect_substr": "csv"},
    {"id": "SC-024", "kind": "unseen_uncertainty", "transcript": UNSEEN_TRANSCRIPT_1, "expect_substr": "dark mode"},
]


async def evaluate_task3() -> dict:
    models = [settings.claude_primary_model, settings.claude_fast_model, "auto"]
    rows: list[dict] = []
    summaries: dict[str, dict] = {}

    for model_name in models:
        t_pipe = time.perf_counter()
        a1 = await analyze_transcript(SEED_MEETINGS[0]["raw_text"], is_followup=False, model_override=model_name)
        a2 = await analyze_transcript(SEED_MEETINGS[1]["raw_text"], is_followup=False, model_override=model_name)
        a3 = await analyze_transcript(SEED_MEETINGS[2]["raw_text"], is_followup=True, model_override=model_name)
        au = await analyze_transcript(UNSEEN_TRANSCRIPT_1, is_followup=False, model_override=model_name)

        feas1 = await check_requirements_feasibility(a1["requirements"])
        feas3 = await check_requirements_feasibility(a3["requirements"])
        est1 = estimate_tasks(a1["requirements"], feas1)
        est3 = estimate_tasks(a3["requirements"], feas3)
        sow1 = generate_scope_of_work("Civic Search", "Civic Partners", a1, feas1)
        diff = compare_against_baseline(
            baseline_version=1,
            baseline_reqs=a1["requirements"],
            baseline_estimates=est1,
            baseline_deadlines=a1["constraints_and_deadlines"],
            new_reqs=a3["requirements"],
            new_estimates=est3,
            new_deadlines=a3["constraints_and_deadlines"],
            explicit_removals=a3["explicit_removals"],
        )
        prop1 = generate_proposal("Civic Search", "Civic Partners", sow1, est1, 125.0, "USD", 0.0, None)
        base_pipe_ms = (time.perf_counter() - t_pipe) * 1000.0

        passed_cnt = 0
        latencies: list[float] = []
        total_actual_cost = a1["cost_usd"] + a2["cost_usd"] + a3["cost_usd"] + au["cost_usd"]
        total_projected_cost = (
            a1.get("estimated_claude_cost_usd", 0.0)
            + a2.get("estimated_claude_cost_usd", 0.0)
            + a3.get("estimated_claude_cost_usd", 0.0)
            + au.get("estimated_claude_cost_usd", 0.0)
        )

        for case in EVAL_CASES:
            t0 = time.perf_counter()
            passed = False
            reason = ""
            kind = case["kind"]

            if kind in ("extraction", "followup_addition", "followup_modification"):
                src = a1 if case["transcript"] == SEED_MEETINGS[0]["raw_text"] else (a2 if case["transcript"] == SEED_MEETINGS[1]["raw_text"] else a3)
                keys = {r["canonical_key"] for r in src["requirements"]}
                passed = case["expect_key"] in keys
                if not passed:
                    reason = f"missing:{case['expect_key']}"
            elif kind == "uncertainty":
                passed = any(r["canonical_key"] == case["expect_unclear_key"] and r["status"] == "unclear" for r in a1["requirements"])
                if not passed:
                    reason = "unclear_status_not_preserved"
            elif kind == "followup_removal":
                keys = {r["canonical_key"] for r in a3["requirements"]}
                passed = case["forbid_key"] not in keys
                if not passed:
                    reason = f"removed_key_still_present:{case['forbid_key']}"
            elif kind == "diff_added":
                passed = any(r["canonical_key"] == case["check"] for r in diff["added"])
            elif kind == "diff_removed":
                passed = any(r["canonical_key"] == case["check"] for r in diff["removed"])
            elif kind == "diff_modified":
                passed = any(r["canonical_key"] == case["check"] for r in diff["modified"])
            elif kind == "diff_oos_deadline":
                passed = any(r["canonical_key"] == case["check"] for r in diff["out_of_scope_flagged"])
            elif kind == "sow_sections":
                passed = len(sow1.keys()) == 10
            elif kind == "estimate_bounds":
                s = est1["summary"]
                passed = 0 < s["total_low_hours"] <= s["total_likely_hours"] <= s["total_high_hours"]
            elif kind == "proposal_approval_flag":
                passed = prop1.get("approval_required_before_send") is True
            elif kind == "unseen_extraction":
                sub = str(case["expect_substr"]).lower()
                passed = any(sub in r["description"].lower() for r in au["requirements"])
                if not passed:
                    reason = f"missing_unseen:{sub}"
            elif kind == "unseen_uncertainty":
                sub = str(case["expect_substr"]).lower()
                passed = any(sub in r["description"].lower() and r["status"] == "unclear" for r in au["requirements"])
                if not passed:
                    reason = f"unseen_uncertainty_missed:{sub}"

            lat_ms = round((time.perf_counter() - t0) * 1000 + (base_pipe_ms / len(EVAL_CASES)), 2)
            latencies.append(lat_ms)
            if passed:
                passed_cnt += 1

            rows.append(
                {
                    "task": "meeting_to_scope",
                    "case_id": case["id"],
                    "kind": kind,
                    "model": model_name,
                    "routed_to": a1.get("model", model_name),
                    "mode": a1["mode"],
                    "quality": 1.0 if passed else 0.0,
                    "latency_ms": lat_ms,
                    "cost_usd": round(total_actual_cost / len(EVAL_CASES), 6),
                    "projected_claude_cost_usd": round(total_projected_cost / len(EVAL_CASES), 6),
                    "passed": passed,
                    "failure_reason": reason,
                }
            )

        sorted_lat = sorted(latencies)
        summaries[model_name] = {
            "total_cases": len(EVAL_CASES),
            "passed": passed_cnt,
            "quality_pct": round(100 * passed_cnt / len(EVAL_CASES), 2),
            "median_latency_ms": sorted_lat[len(sorted_lat) // 2],
            "p95_latency_ms": sorted_lat[min(len(sorted_lat) - 1, int(len(sorted_lat) * 0.95))],
            "total_cost_usd": round(total_actual_cost, 6),
            "projected_claude_cost_usd": round(total_projected_cost, 6),
            "mode": a1["mode"],
        }

    evals_dir = TASK3_DIR.parent / "evals"
    evals_dir.mkdir(parents=True, exist_ok=True)
    csv_path = evals_dir / "task3_eval_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    (evals_dir / "task3_eval_summary.json").write_text(json.dumps({"models": summaries}, indent=2), encoding="utf-8")
    return {"summaries": summaries, "csv_path": str(csv_path)}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(evaluate_task3()), indent=2))
