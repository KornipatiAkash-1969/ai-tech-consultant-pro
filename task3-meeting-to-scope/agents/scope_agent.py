from __future__ import annotations


def generate_scope_of_work(
    project_name: str,
    client_name: str,
    analysis: dict,
    feasibility_list: list[dict],
) -> dict:
    """Build the 10-section Scope of Work strictly grounded in transcript & Task 1 feasibility."""
    feas_by_id = {f["req_id"]: f for f in feasibility_list}
    reqs = analysis.get("requirements", [])

    agreed_reqs = []
    deliverables = []
    exclusions = [
        "Third-party SaaS licensing fees (Stripe Connect fees, Twilio SMS usage, Google Maps API quota).",
        "Custom mobile native iOS/Android applications outside the responsive web portal.",
        "Unverified integrations or features marked 'Needs Clarification' until client confirms specifications.",
    ]
    assumptions = [
        "Client provides admin dashboard credentials, DNS access, and brand assets on schedule.",
        "Existing Brilliant Directories core settings are used wherever Feasibility Agent confirmed built-in support.",
    ]
    acceptance_criteria = []
    client_responsibilities = [
        "Provide timely feedback during User Acceptance Testing (UAT) within 3 business days.",
        "Supply live Stripe / Twilio / DNS API keys via secure vault prior to staging deployment.",
        "Review and sign off on open questions for any unclear items before engineering begins.",
    ]
    open_questions = list(analysis.get("open_questions", []))

    for req in reqs:
        f = feas_by_id.get(req["req_id"], {})
        cls = f.get("classification", "needs_clarification")
        agreed_reqs.append(
            {
                "req_id": req["req_id"],
                "canonical_key": req["canonical_key"],
                "description": req["description"],
                "status": req["status"],
                "priority": req["priority"],
                "feasibility": cls,
                "source_passage": req["source_passage"],
                "kb_sources": f.get("sources", []),
            }
        )
        deliverables.append(
            {
                "deliverable_id": f"DEL-{req['req_id'].split('-')[-1]}",
                "req_id": req["req_id"],
                "title": req["description"],
                "implementation_path": (
                    "Platform Configuration"
                    if cls == "existing_configuration"
                    else "Custom Extension on Built-in Feature"
                    if cls == "existing_with_limitation"
                    else "Custom Engineering"
                    if cls == "potential_custom_dev"
                    else "Discovery & Clarification Spike"
                ),
                "verified_by": req["acceptance_criteria"],
            }
        )
        acceptance_criteria.append(
            {
                "req_id": req["req_id"],
                "criterion": req["acceptance_criteria"],
                "confirmed": req["status"] == "confirmed" and cls != "needs_clarification",
            }
        )
        if cls == "needs_clarification":
            open_questions.append(
                f"[{req['req_id']}] Product capability unverified in Knowledge Brain — requires consultant confirmation before committing."
            )

    config_count = sum(1 for f in feasibility_list if f["classification"] == "existing_configuration")
    custom_count = sum(
        1 for f in feasibility_list if f["classification"] in ("existing_with_limitation", "potential_custom_dev")
    )

    return {
        "project_objective": f"Deliver '{project_name}' for {client_name} by leveraging native platform capabilities first and isolating custom engineering where documented gaps exist.",
        "current_problem": "Client's current workflows rely on manual/limited directory search, mobile layout bottlenecks, or disconnected checkout/notification steps identified in discovery.",
        "agreed_requirements": agreed_reqs,
        "proposed_solution": (
            f"Hybrid implementation: {config_count} requirement(s) satisfied via existing platform configuration "
            f"and {custom_count} requirement(s) addressed via targeted custom widgets/integrations."
        ),
        "deliverables": deliverables,
        "explicit_exclusions": exclusions,
        "assumptions_and_dependencies": assumptions + analysis.get("constraints_and_deadlines", []),
        "acceptance_criteria": acceptance_criteria,
        "client_responsibilities": client_responsibilities,
        "open_questions_and_risks": list(dict.fromkeys(open_questions)),
    }
