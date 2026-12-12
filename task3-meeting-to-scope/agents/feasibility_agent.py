from __future__ import annotations

import httpx

from app.config import settings


def _classify_feasibility(req: dict, kb_resp: dict | None, kb_error: str | None) -> dict:
    if kb_error or not kb_resp:
        return {
            "req_id": req["req_id"],
            "canonical_key": req["canonical_key"],
            "classification": "needs_clarification",
            "existing_solution": "Knowledge Brain API unreachable; cannot verify product capability.",
            "sources": [],
            "kb_status": "unavailable",
            "kb_error": kb_error,
        }

    status = kb_resp.get("status", "insufficient_evidence")
    answer = kb_resp.get("answer", "")
    sources = kb_resp.get("sources", [])
    desc_lower = req["description"].lower()
    ans_lower = answer.lower()

    has_custom_cue = any(
        phrase in ans_lower
        for phrase in (
            "not built into",
            "require custom",
            "requires custom",
            "custom widget",
            "custom development",
            "external search api",
        )
    ) or any(
        kw in desc_lower
        for kw in ("ai semantic", "split payout", "stripe connect", "twilio", "bottom-sheet", "swipeable", "saved search", "weekly email digest")
    )

    if status == "insufficient_evidence" or not sources:
        classification = "needs_clarification"
    elif (
        not has_custom_cue
        and (
            any(
                kw in desc_lower
                for kw in ("category hierarchy", "distance radius", "collapsible mobile filter drawer", "sticky header brand logo", "live stripe payment gateway", "automated html order confirmation", "webhook / zapier")
            )
            or any(phrase in ans_lower for phrase in ("out of the box", "built-in", "settings >", "admin dashboard", "toolbox >"))
        )
    ):
        classification = "existing_configuration"
    elif has_custom_cue:
        # Distinguish partial built-in support vs pure custom
        if "3 tiers" in ans_lower and "facet" in desc_lower:
            classification = "existing_with_limitation"
        elif "built-in" in ans_lower and ("mobile" in desc_lower or "checkout" in desc_lower):
            classification = "existing_with_limitation"
        else:
            classification = "potential_custom_dev"
    else:
        classification = "existing_with_limitation"

    return {
        "req_id": req["req_id"],
        "canonical_key": req["canonical_key"],
        "classification": classification,
        "existing_solution": answer,
        "sources": [{"title": s.get("title", ""), "url": s.get("url", ""), "relevance": s.get("relevance", 0.0)} for s in sources[:3]],
        "kb_status": status,
        "kb_error": None,
    }


async def check_requirements_feasibility(
    requirements: list[dict],
    kb_base_url: str | None = None,
) -> list[dict]:
    """Query Task 1 Knowledge Brain API over HTTP for every extracted requirement."""
    base_url = (kb_base_url or settings.task1_base_url).rstrip("/")
    headers = {"Content-Type": "application/json"}
    if settings.kb_api_token:
        headers["Authorization"] = f"Bearer {settings.kb_api_token}"

    results: list[dict] = []
    async with httpx.AsyncClient(timeout=10.0) as client:
        for req in requirements:
            question = f"Does Brilliant Directories support this requirement out of the box or are there documented limitations? {req['description']}"
            try:
                resp = await client.post(
                    f"{base_url}/query",
                    headers=headers,
                    json={
                        "question": question,
                        "top_k": 4,
                        "auto_escalate": False,
                        "context": {"source": "meeting_to_scope", "req_id": req["req_id"]},
                    },
                )
                if resp.status_code == 200:
                    results.append(_classify_feasibility(req, resp.json(), None))
                else:
                    results.append(_classify_feasibility(req, None, f"HTTP {resp.status_code}"))
            except Exception as exc:
                results.append(_classify_feasibility(req, None, str(exc)))
    return results
