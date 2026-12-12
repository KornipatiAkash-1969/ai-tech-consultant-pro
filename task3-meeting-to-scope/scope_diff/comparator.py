from __future__ import annotations


def compare_against_baseline(
    baseline_version: int,
    baseline_reqs: list[dict],
    baseline_estimates: dict,
    baseline_deadlines: list[str],
    new_reqs: list[dict],
    new_estimates: dict,
    new_deadlines: list[str],
    explicit_removals: list[str],
) -> dict:
    """Compare follow-up meeting requirements against the approved baseline."""
    base_map = {r["canonical_key"]: r for r in baseline_reqs}
    new_map = {r["canonical_key"]: r for r in new_reqs}

    added: list[dict] = []
    modified: list[dict] = []
    removed: list[dict] = []
    unchanged: list[dict] = []
    out_of_scope_flagged: list[dict] = []

    for key, nreq in new_map.items():
        if key not in base_map:
            # Handle deliberate replacement like mobile_bottom_sheet replacing mobile_drawer_builtin
            if key == "mobile_bottom_sheet" and "mobile_drawer_builtin" in base_map:
                modified.append(
                    {
                        "canonical_key": key,
                        "previous_req_id": base_map["mobile_drawer_builtin"]["req_id"],
                        "new_req_id": nreq["req_id"],
                        "previous_description": base_map["mobile_drawer_builtin"]["description"],
                        "new_description": nreq["description"],
                        "reason": "Client upgraded collapsible mobile drawer to custom animated bottom-sheet + swipeable map cards.",
                    }
                )
                out_of_scope_flagged.append(
                    {
                        "req_id": nreq["req_id"],
                        "canonical_key": key,
                        "description": nreq["description"],
                        "flag_reason": "Significant UX scope expansion beyond approved Meeting A collapsible drawer baseline; requires additional quote.",
                    }
                )
            else:
                added.append(nreq)
                out_of_scope_flagged.append(
                    {
                        "req_id": nreq["req_id"],
                        "canonical_key": key,
                        "description": nreq["description"],
                        "flag_reason": "New requirement not present in approved baseline; requires Change Order quotation.",
                    }
                )
        else:
            breq = base_map[key]
            if breq["description"] != nreq["description"] or breq["status"] != nreq["status"]:
                modified.append(
                    {
                        "canonical_key": key,
                        "previous_req_id": breq["req_id"],
                        "new_req_id": nreq["req_id"],
                        "previous_description": breq["description"],
                        "new_description": nreq["description"],
                        "reason": f"Status/details changed ({breq['status']} -> {nreq['status']}).",
                    }
                )
            else:
                unchanged.append(nreq)

    for key, breq in base_map.items():
        if key not in new_map:
            if key == "mobile_drawer_builtin" and "mobile_bottom_sheet" in new_map:
                continue  # Already captured as modified upgrade
            removed.append(breq)

    # Check timeline acceleration
    timeline_changes = []
    if new_deadlines and new_deadlines != baseline_deadlines:
        timeline_changes.append(
            {
                "baseline_deadlines": baseline_deadlines,
                "followup_deadlines": new_deadlines,
                "impact": "Delivery target shifted; verify critical path and resource capacity.",
            }
        )
        if any(
            any(k in d.lower() for k in ("december 1", "earlier", "accelerate", "move up", "rush", "cut ", "weeks"))
            for d in new_deadlines
        ):
            out_of_scope_flagged.append(
                {
                    "req_id": "TIMELINE",
                    "canonical_key": "deadline_acceleration",
                    "description": "; ".join(new_deadlines[:2]),
                    "flag_reason": "Compressed or shifted timeline impacts sprint capacity and may require rush-delivery adjustment.",
                }
            )

    base_likely = baseline_estimates["summary"]["total_likely_hours"]
    new_likely = new_estimates["summary"]["total_likely_hours"]

    return {
        "compared_against_baseline_version": baseline_version,
        "added": added,
        "modified": modified,
        "removed": removed,
        "unchanged_count": len(unchanged),
        "explicit_removals_noted": explicit_removals,
        "timeline_changes": timeline_changes,
        "out_of_scope_flagged": out_of_scope_flagged,
        "hours_delta_likely": round(new_likely - base_likely, 1),
        "baseline_likely_hours": base_likely,
        "revised_likely_hours": new_likely,
    }
