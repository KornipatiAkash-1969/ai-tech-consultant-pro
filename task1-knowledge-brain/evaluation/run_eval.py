from __future__ import annotations

import asyncio
import csv
import json
import sys
from pathlib import Path

TASK1_DIR = Path(__file__).resolve().parents[1]
if str(TASK1_DIR) not in sys.path:
    sys.path.insert(0, str(TASK1_DIR))

from app.config import settings
from db.database import init_db
from ingestion.crawler import run_ingestion
from rag.qa import answer_question


async def evaluate_task1(models: list[str] | None = None, out_dir: Path | None = None) -> dict:
    init_db()
    await run_ingestion(mode="seed_corpus", max_pages=25)

    cases_path = Path(__file__).resolve().parent / "eval_cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    target_models = models or [settings.claude_primary_model, settings.claude_fast_model, "auto"]
    output_dir = out_dir or (TASK1_DIR.parent / "evals")
    output_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    summaries: dict[str, dict] = {}

    for model_name in target_models:
        passed_cnt = 0
        citation_hits = 0
        abstention_cases = 0
        abstention_hits = 0
        latencies: list[float] = []
        total_cost = 0.0
        projected_cost = 0.0
        routed_haiku = 0
        routed_sonnet = 0

        for case in cases:
            res = await answer_question(
                question=case["question"],
                request_id=f"eval-{case['case_id']}-{model_name[:10]}",
                model_override=model_name,
                auto_escalate=False,
            )
            status_ok = res["status"] == case["expected_status"]
            ans_lower = res["answer"].lower()
            kw_ok = all(kw.lower() in ans_lower for kw in case["expected_keywords"]) if case["expected_keywords"] else True
            url_sub = case["expected_url_substring"]
            cite_ok = any(url_sub in s["url"] for s in res["sources"]) if url_sub else True
            if url_sub and cite_ok:
                citation_hits += 1
            if case["expected_status"] == "insufficient_evidence":
                abstention_cases += 1
                if status_ok:
                    abstention_hits += 1

            passed = status_ok and kw_ok and cite_ok
            if passed:
                passed_cnt += 1
            latencies.append(res["latency_ms"])
            total_cost += res["cost_usd"]
            projected_cost += res.get("estimated_claude_cost_usd", 0.0)
            if "haiku" in str(res.get("model", "")).lower():
                routed_haiku += 1
            else:
                routed_sonnet += 1

            failure_reason = ""
            if not passed:
                reasons = []
                if not status_ok:
                    reasons.append(f"status={res['status']}!=expected({case['expected_status']})")
                if not kw_ok:
                    reasons.append("missing_keywords")
                if not cite_ok:
                    reasons.append("missing_citation")
                failure_reason = ";".join(reasons)

            rows.append(
                {
                    "task": "knowledge_brain",
                    "case_id": case["case_id"],
                    "category": case["category"],
                    "model": model_name,
                    "routed_to": res.get("model", model_name),
                    "mode": res["mode"],
                    "expected_status": case["expected_status"],
                    "actual_status": res["status"],
                    "quality": 1.0 if passed else 0.0,
                    "latency_ms": res["latency_ms"],
                    "cost_usd": res["cost_usd"],
                    "projected_claude_cost_usd": res.get("estimated_claude_cost_usd", 0.0),
                    "passed": passed,
                    "failure_reason": failure_reason,
                }
            )

        lat_sorted = sorted(latencies)
        median_lat = lat_sorted[len(lat_sorted) // 2] if lat_sorted else 0.0
        p95_lat = lat_sorted[min(len(lat_sorted) - 1, int(len(lat_sorted) * 0.95))] if lat_sorted else 0.0
        non_abstain = len(cases) - abstention_cases
        summaries[model_name] = {
            "total_cases": len(cases),
            "passed": passed_cnt,
            "quality_pct": round(100 * passed_cnt / len(cases), 2),
            "citation_accuracy_pct": round(100 * citation_hits / max(1, non_abstain), 2),
            "abstention_accuracy_pct": round(100 * abstention_hits / max(1, abstention_cases), 2),
            "median_latency_ms": round(median_lat, 2),
            "p95_latency_ms": round(p95_lat, 2),
            "total_cost_usd": round(total_cost, 6),
            "projected_claude_cost_usd": round(projected_cost, 6),
            "routed_haiku_count": routed_haiku,
            "routed_sonnet_count": routed_sonnet,
            "mode": rows[-1]["mode"] if rows else "local_fallback",
        }

    csv_path = output_dir / "task1_eval_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary_path = output_dir / "task1_eval_summary.json"
    summary_path.write_text(json.dumps({"models": summaries}, indent=2), encoding="utf-8")
    return {"summaries": summaries, "csv_path": str(csv_path)}


if __name__ == "__main__":
    result = asyncio.run(evaluate_task1())
    print(json.dumps(result, indent=2))
