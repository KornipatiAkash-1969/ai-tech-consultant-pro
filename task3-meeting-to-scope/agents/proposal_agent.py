from __future__ import annotations


def generate_proposal(
    project_name: str,
    client_name: str,
    sow: dict,
    estimates: dict,
    hourly_rate: float,
    currency: str,
    tax_rate: float,
    scope_diff: dict | None = None,
) -> dict:
    """Assemble consistent client-ready proposal with configurable commercial pricing."""
    summary = estimates["summary"]
    low_h = summary["total_low_hours"]
    likely_h = summary["total_likely_hours"]
    high_h = summary["total_high_hours"]

    subtotal_likely = round(likely_h * hourly_rate, 2)
    tax_amount = round(subtotal_likely * tax_rate, 2)
    total_likely = round(subtotal_likely + tax_amount, 2)

    milestones = [
        {"milestone": "M1 — Discovery Sign-off & Platform Configuration", "effort_share": "25%", "exit_criteria": "Native settings configured & open questions closed"},
        {"milestone": "M2 — Custom Extensions & Integrations Complete", "effort_share": "50%", "exit_criteria": "Staging build passes automated & QA checks"},
        {"milestone": "M3 — Client UAT & Production Launch", "effort_share": "25%", "exit_criteria": "Client acceptance criteria verified & production cutover"},
    ]

    return {
        "title": f"Project Proposal: {project_name}",
        "client_name": client_name,
        "executive_summary": sow["project_objective"],
        "problem_and_solution": {
            "problem": sow["current_problem"],
            "solution": sow["proposed_solution"],
        },
        "deliverables_count": len(sow["deliverables"]),
        "milestones": milestones,
        "pricing": {
            "hourly_rate": hourly_rate,
            "currency": currency,
            "tax_rate": tax_rate,
            "low_estimate_total": round(low_h * hourly_rate * (1 + tax_rate), 2),
            "likely_estimate_subtotal": subtotal_likely,
            "likely_tax_amount": tax_amount,
            "likely_estimate_total": total_likely,
            "high_estimate_total": round(high_h * hourly_rate * (1 + tax_rate), 2),
            "pricing_disclaimer": "Non-binding estimate pending human consultant approval and confirmation of open questions.",
        },
        "exclusions": sow["explicit_exclusions"],
        "risks_and_open_questions": sow["open_questions_and_risks"],
        "change_summary": scope_diff if scope_diff else None,
        "approval_required_before_send": True,
    }
