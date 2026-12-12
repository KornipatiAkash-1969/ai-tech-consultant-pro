from __future__ import annotations


_EFFORT_PROFILES: dict[str, tuple[tuple[str, float, float, float], ...]] = {
    "existing_configuration": (
        ("Requirements verification & admin configuration", 1.5, 2.5, 4.0),
        ("Staging QA & acceptance verification", 1.0, 1.5, 2.5),
    ),
    "existing_with_limitation": (
        ("Requirements & widget architecture design", 2.0, 3.0, 5.0),
        ("Backend / Widget extension implementation", 5.0, 8.0, 13.0),
        ("Frontend styling & responsive QA", 3.0, 5.0, 8.0),
        ("Automated & acceptance testing", 2.0, 3.5, 6.0),
    ),
    "potential_custom_dev": (
        ("Technical design & API/schema specification", 3.0, 5.0, 8.0),
        ("Backend integration & core logic", 8.0, 13.0, 20.0),
        ("Frontend UI & edge-case handling", 5.0, 8.0, 14.0),
        ("Integration, automated & UAT testing", 4.0, 6.0, 10.0),
    ),
    "needs_clarification": (
        ("Discovery spike & Knowledge Brain expert escalation", 2.0, 4.0, 8.0),
    ),
}


def estimate_tasks(requirements: list[dict], feasibility_list: list[dict]) -> dict:
    """Break requirements into engineering tasks with Low / Likely / High hour bounds."""
    feas_by_id = {f["req_id"]: f for f in feasibility_list}
    tasks: list[dict] = []
    total_low = 0.0
    total_likely = 0.0
    total_high = 0.0

    for req in requirements:
        f = feas_by_id.get(req["req_id"], {})
        cls = f.get("classification", "needs_clarification")
        profile = _EFFORT_PROFILES.get(cls, _EFFORT_PROFILES["needs_clarification"])

        # Adjust slightly for complexity keywords
        desc_low = req["description"].lower()
        multiplier = 1.25 if any(k in desc_low for k in ("ai semantic", "stripe connect", "bottom-sheet")) else 1.0

        for step_name, low, likely, high in profile:
            l_h = round(low * multiplier, 1)
            m_h = round(likely * multiplier, 1)
            h_h = round(high * multiplier, 1)
            total_low += l_h
            total_likely += m_h
            total_high += h_h
            tasks.append(
                {
                    "task_id": f"TSK-{len(tasks) + 1:03d}",
                    "req_id": req["req_id"],
                    "canonical_key": req["canonical_key"],
                    "deliverable": req["description"],
                    "task_name": step_name,
                    "feasibility_class": cls,
                    "low_hours": l_h,
                    "likely_hours": m_h,
                    "high_hours": h_h,
                    "uncertainty": "high" if cls in ("potential_custom_dev", "needs_clarification") or req["status"] == "unclear" else "low",
                    "reasoning": f"Derived from feasibility classification '{cls}' and requirement scope.",
                    "assumptions": "Assumes prompt client asset/credential handoff and stable staging environment.",
                }
            )

    # Add project management & deployment overhead (10%)
    pm_low = round(total_low * 0.10, 1)
    pm_likely = round(total_likely * 0.10, 1)
    pm_high = round(total_high * 0.12, 1)
    tasks.append(
        {
            "task_id": f"TSK-{len(tasks) + 1:03d}",
            "req_id": "PROJECT",
            "canonical_key": "deployment_docs",
            "deliverable": "Deployment, Runbook & Client Handover",
            "task_name": "Production deployment, monitoring & documentation",
            "feasibility_class": "standard_delivery",
            "low_hours": pm_low,
            "likely_hours": pm_likely,
            "high_hours": pm_high,
            "uncertainty": "low",
            "reasoning": "10-12% release engineering and handover overhead.",
            "assumptions": "Single production cutover window.",
        }
    )

    return {
        "tasks": tasks,
        "summary": {
            "total_low_hours": round(total_low + pm_low, 1),
            "total_likely_hours": round(total_likely + pm_likely, 1),
            "total_high_hours": round(total_high + pm_high, 1),
            "task_count": len(tasks),
        },
    }
