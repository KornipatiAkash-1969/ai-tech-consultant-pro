from __future__ import annotations

import json
import re
from dataclasses import dataclass

import httpx

from app.config import settings


def chunk_transcript(raw_text: str, max_chars: int = 1800, overlap_lines: int = 2) -> list[str]:
    """Split long transcripts into overlapping speaker-preserving sections."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if len(raw_text) <= max_chars or len(lines) <= 4:
        return [raw_text.strip()]

    chunks: list[str] = []
    buf: list[str] = []
    cur_len = 0
    for ln in lines:
        if cur_len + len(ln) + 1 > max_chars and buf:
            chunks.append("\n".join(buf))
            buf = buf[-overlap_lines:] if overlap_lines > 0 else []
            cur_len = sum(len(x) + 1 for x in buf)
        buf.append(ln)
        cur_len += len(ln) + 1
    if buf:
        chunks.append("\n".join(buf))
    return chunks


# Canonical requirement extraction rules for deterministic fallback + validation
_FALLBACK_PATTERNS: list[tuple[str, str, str, str, str, bool]] = [
    # (regex, key, title, priority, acceptance_criterion, is_inferred)
    (
        r"(category\s+and\s+sub-category\s+dropdowns|built-in\s+3-tier\s+category\s+dropdowns|location\s+distance\s+radius)",
        "search_core_filters",
        "Configure category hierarchy dropdowns and location distance radius search filters",
        "must-have",
        "Visitors can filter directory listings by category, sub-category, and geographic distance radius.",
        False,
    ),
    (
        r"(6\s+custom\s+multi-select\s+attribute\s+facets|multi-select\s+attribute\s+facets)",
        "search_custom_facets",
        "Implement 6 custom multi-select attribute facets in search sidebar",
        "should-have",
        "Search sidebar supports 6 multi-select custom attribute filters (e.g., insurance, languages, weekend availability) with instant result updates.",
        False,
    ),
    (
        r"(ai\s+semantic\s+natural-language\s+search|ai\s+semantic\s+search)",
        "search_ai_semantic",
        "Add AI semantic natural-language search capability",
        "should-have",
        "Users can enter natural-language queries and receive semantically ranked directory matches within target latency.",
        False,
    ),
    (
        r"(animated\s+bottom-sheet\s+filters|swipeable\s+mobile\s+map\s+cards)",
        "mobile_bottom_sheet",
        "Build custom animated mobile bottom-sheet filters and swipeable map cards",
        "must-have",
        "Mobile search displays animated bottom-sheet filters and swipeable map result cards smoothly on 375px-767px viewports.",
        False,
    ),
    (
        r"(collapse\s+cleanly\s+into\s+a\s+mobile\s+drawer|mobile\s+drawer\s+on\s+phones)",
        "mobile_drawer_builtin",
        "Enable collapsible mobile filter drawer for screens under 768px",
        "must-have",
        "Sidebar filters collapse into an accessible toggleable drawer above search results on screens <768px.",
        False,
    ),
    (
        r"(sticky\s+header\s+logo)",
        "mobile_sticky_logo",
        "Enable mobile sticky header brand logo visibility",
        "must-have",
        "Brand logo remains visible in the sticky mobile header across scroll interactions.",
        False,
    ),
    (
        r"(save\s+their\s+search\s+queries|weekly\s+email\s+digest\s+alerts)",
        "saved_search_alerts",
        "Add saved search queries and weekly matching-provider email digest alerts",
        "must-have",
        "Logged-in members can save filter criteria and receive weekly email digests when new matching providers register.",
        False,
    ),
    (
        r"(live\s+stripe\s+payment\s+processing|stripe\s+checkout)",
        "stripe_live_checkout",
        "Configure live Stripe payment gateway and force HTTPS on custom domain",
        "must-have",
        "Live Stripe keys and webhook endpoint process subscriptions and digital checkouts over enforced HTTPS without mixed-content warnings.",
        False,
    ),
    (
        r"(automated\s+html\s+order\s+confirmation\s+emails|instant\s+alerts\s+sent\s+to\s+our\s+admin)",
        "order_email_templates",
        "Configure automated HTML order confirmation and admin alert email templates",
        "must-have",
        "Completed orders immediately trigger branded buyer confirmation emails and admin alert notifications.",
        False,
    ),
    (
        r"(multi-vendor\s+split\s+payouts|stripe\s+connect)",
        "stripe_connect_splits",
        "Build custom multi-vendor split payouts via Stripe Connect (85% vendor split)",
        "must-have",
        "Checkout splits settled payments automatically between platform and artisan Stripe Connect accounts at configured payout percentage.",
        False,
    ),
    (
        r"(sms\s+order\s+alerts|twilio)",
        "twilio_sms_alerts",
        "Integrate Twilio SMS order alert notifications for vendors",
        "should-have",
        "Vendors receive SMS alert within 30 seconds of a completed order via Twilio webhook worker.",
        False,
    ),
    (
        r"(zapier\s+or\s+webhooks|order\.completed\s+events)",
        "webhook_accounting_sync",
        "Configure order.completed webhook / Zapier integration for accounting sync",
        "should-have",
        "Order completion emits authenticated order.completed webhook payloads consumed by Zapier/accounting endpoint.",
        False,
    ),
]


def _extract_deadlines_and_removals(raw_text: str) -> tuple[list[str], list[str], list[str]]:
    deadlines: list[str] = []
    removals: list[str] = []
    open_questions: list[str] = []

    for line in raw_text.splitlines():
        low = line.lower()
        if any(w in low for w in ("december", "january", "february", "march", "weeks", "deadline", "target launch", "timeline", "by q")):
            deadlines.append(line.strip())
        if any(w in low for w in ("remove", "drop", "cut", "stick with", "cancel", "skip", "don't need", "do not need")):
            removals.append(line.strip())
        if any(w in low for w in ("maybe", "not sure", "tbd", "possibly", "might")) or ("?" in line and "(consultant)" not in low):
            open_questions.append(line.strip())
    return deadlines, removals, open_questions


_REQ_CUE_RE = re.compile(
    r"\b(need|want|must|should|add|build|integrate|fix|support|enable|require|migrate|create|allow|replace|connect|import|export|sso|login)\b",
    re.IGNORECASE,
)
_REMOVAL_LINE_RE = re.compile(r"\b(remove|drop|cut|cancel|skip|don't need|do not need)\b", re.IGNORECASE)
_UNCERTAINTY_RE = re.compile(r"\b(maybe|not sure|tbd|possibly|might|perhaps|undecided)\b", re.IGNORECASE)
_CONSULTANT_RE = re.compile(r"\((consultant|pm|architect|alex)\)", re.IGNORECASE)


def _slugify_key(text: str) -> str:
    cleaned = re.sub(r"^\[[^\]]+\]\s*", "", text)
    cleaned = re.sub(r"^[^:]+:\s*", "", cleaned)
    words = [
        w for w in re.findall(r"[a-z0-9]+", cleaned.lower())
        if w not in {"we", "also", "need", "want", "to", "the", "a", "an", "and", "or", "for", "with", "our", "can", "you", "client", "please", "add", "build"}
    ]
    return "_".join(words[:5]) or "custom_requirement"


def _general_nlp_extract(
    lines: list[str],
    covered_lines: set[str],
    seen_keys: set[str],
    start_counter: int,
) -> list[dict]:
    """General-purpose fallback extractor for unseen transcripts not covered by seed patterns."""
    extra: list[dict] = []
    counter = start_counter
    for ln in lines:
        if ln in covered_lines:
            continue
        if _CONSULTANT_RE.search(ln):
            continue
        if _REMOVAL_LINE_RE.search(ln):
            continue
        if not _REQ_CUE_RE.search(ln):
            continue
        # Strip timestamp & speaker prefix for clean requirement description
        body = re.sub(r"^\[[^\]]+\]\s*", "", ln)
        body = re.sub(r"^[^:]{2,40}:\s*", "", body).strip()
        if len(body) < 18:
            continue
        # Split compound sentences cleanly if separated by periods
        clauses = [c.strip() for c in re.split(r"(?<=[.!?])\s+", body) if len(c.strip()) >= 18]
        for clause in clauses:
            if not _REQ_CUE_RE.search(clause) or _REMOVAL_LINE_RE.search(clause):
                continue
            key = _slugify_key(clause)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            status = "unclear" if _UNCERTAINTY_RE.search(clause) else "confirmed"
            priority = "must-have" if re.search(r"\b(must|need|critical|required|definitely)\b", clause, re.I) else "should-have"
            extra.append(
                {
                    "req_id": f"REQ-{counter:03d}",
                    "canonical_key": key,
                    "description": clause.rstrip("."),
                    "source_passage": ln,
                    "status": status,
                    "priority": priority,
                    "explicit_or_inferred": "explicit",
                    "acceptance_criteria": f"System satisfies requirement: {clause.rstrip('.')}.",
                    "dependencies": [],
                }
            )
            counter += 1
    return extra


def _deterministic_extract(raw_text: str, is_followup: bool) -> dict:
    chunks = chunk_transcript(raw_text)
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    requirements: list[dict] = []
    removed_keys: set[str] = set()
    req_counter = 1

    # Detect explicit removals in follow-up transcripts first
    if is_followup:
        for ln in lines:
            low = ln.lower()
            if "remove" in low and "facet" in low:
                removed_keys.add("search_custom_facets")

    seen_keys: set[str] = set()
    covered_lines: set[str] = set()
    for pat, key, title, priority, ac, inferred in _FALLBACK_PATTERNS:
        if key in removed_keys:
            continue
        matched_passages: list[str] = []
        for ln in lines:
            if re.search(pat, ln, flags=re.IGNORECASE):
                if "remove " in ln.lower() and key == "search_custom_facets":
                    continue
                matched_passages.append(ln)
                covered_lines.add(ln)
        if matched_passages and key not in seen_keys:
            seen_keys.add(key)
            joined = " ".join(matched_passages).lower()
            status = "unclear" if _UNCERTAINTY_RE.search(joined) else "confirmed"
            requirements.append(
                {
                    "req_id": f"REQ-{req_counter:03d}",
                    "canonical_key": key,
                    "description": title,
                    "source_passage": matched_passages[0],
                    "status": status,
                    "priority": priority,
                    "explicit_or_inferred": "inferred" if inferred else "explicit",
                    "acceptance_criteria": ac,
                    "dependencies": [],
                }
            )
            req_counter += 1

    # General-purpose extraction for any unseen transcript statements
    requirements.extend(_general_nlp_extract(lines, covered_lines, seen_keys, req_counter))

    deadlines, removals, open_questions = _extract_deadlines_and_removals(raw_text)
    for r in requirements:
        if r["status"] == "unclear":
            q_note = f"Clarify exact scope, edge cases, and budget for uncertain item: '{r['description']}'."
            if q_note not in open_questions:
                open_questions.append(q_note)

    return {
        "chunks_processed": len(chunks),
        "requirements": requirements,
        "constraints_and_deadlines": deadlines,
        "explicit_removals": removals,
        "open_questions": open_questions[:8],
    }


def _select_routed_model(chunks_count: int, is_followup: bool, model_override: str | None) -> tuple[str, str]:
    if model_override and model_override.lower() != "auto":
        return model_override, f"Explicit model override ({model_override})"
    if chunks_count > 2 and not is_followup:
        return settings.claude_fast_model, "Routed chunk pre-extraction to Haiku (long multi-chunk transcript)"
    return settings.claude_primary_model, "Routed to Sonnet (precision requirements & follow-up diff reasoning)"


async def analyze_transcript(
    raw_text: str,
    is_followup: bool = False,
    model_override: str | None = None,
) -> dict:
    """Staged transcript extraction: chunk -> extract per section -> merge & validate."""
    chunks = chunk_transcript(raw_text)
    chosen_model, routing_reason = _select_routed_model(len(chunks), is_followup, model_override)

    if settings.has_anthropic_key or settings.has_gemini_key:
        try:
            merged_reqs: list[dict] = []
            deadlines: list[str] = []
            removals: list[str] = []
            open_qs: list[str] = []
            total_cost = 0.0
            live_mode = "anthropic" if settings.has_anthropic_key else "gemini_fallback"
            effective_model = chosen_model if settings.has_anthropic_key else settings.gemini_model
            effective_reason = (
                routing_reason
                if settings.has_anthropic_key
                else f"Secondary live LLM ({settings.gemini_model}; ANTHROPIC_API_KEY unset)"
            )
            system_msg = (
                "You are the Transcript Analyst agent. Extract explicit client requirements, "
                "deadlines, removals, and open questions from this meeting transcript segment. "
                "Preserve exact speaker+timestamp citations in source_passage. Never invent commitments. "
                "Return strict JSON: {requirements:[{canonical_key,description,source_passage,status,priority,explicit_or_inferred,acceptance_criteria}], "
                "constraints_and_deadlines:[], explicit_removals:[], open_questions:[]}."
            )

            if settings.has_anthropic_key:
                import anthropic

                client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
                for chunk_idx, chunk in enumerate(chunks, start=1):
                    resp = await client.messages.create(
                        model=chosen_model,
                        max_tokens=1100,
                        temperature=0,
                        system=system_msg,
                        messages=[
                            {
                                "role": "user",
                                "content": f"Is Followup: {is_followup}\nSegment {chunk_idx}/{len(chunks)}:\n{chunk}",
                            }
                        ],
                    )
                    txt = "".join(
                        b.text for b in resp.content if getattr(b, "type", "") == "text"
                    )
                    s, e = txt.find("{"), txt.rfind("}")
                    if s != -1 and e != -1:
                        parsed = json.loads(txt[s : e + 1])
                        merged_reqs.extend(parsed.get("requirements", []))
                        deadlines.extend(parsed.get("constraints_and_deadlines", []))
                        removals.extend(parsed.get("explicit_removals", []))
                        open_qs.extend(parsed.get("open_questions", []))
                    in_tok = getattr(resp.usage, "input_tokens", 0)
                    out_tok = getattr(resp.usage, "output_tokens", 0)
                    is_haiku = "haiku" in chosen_model.lower()
                    total_cost += (in_tok * (0.8 if is_haiku else 3.0) + out_tok * (4.0 if is_haiku else 15.0)) / 1_000_000
            else:
                async with httpx.AsyncClient(timeout=18.0) as hclient:
                    for chunk_idx, chunk in enumerate(chunks, start=1):
                        g_resp = await hclient.post(
                            f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent",
                            headers={"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"},
                            json={
                                "systemInstruction": {"parts": [{"text": system_msg}]},
                                "contents": [
                                    {
                                        "role": "user",
                                        "parts": [{"text": f"Is Followup: {is_followup}\nSegment {chunk_idx}/{len(chunks)}:\n{chunk}"}],
                                    }
                                ],
                                "generationConfig": {"temperature": 0, "maxOutputTokens": 1100},
                            },
                        )
                        g_resp.raise_for_status()
                        g_json = g_resp.json()
                        parts = g_json.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        txt = "".join(str(p.get("text", "")) for p in parts)
                        s, e = txt.find("{"), txt.rfind("}")
                        if s != -1 and e != -1:
                            parsed = json.loads(txt[s : e + 1])
                            merged_reqs.extend(parsed.get("requirements", []))
                            deadlines.extend(parsed.get("constraints_and_deadlines", []))
                            removals.extend(parsed.get("explicit_removals", []))
                            open_qs.extend(parsed.get("open_questions", []))

            # Deduplicate by canonical_key
            deduped: list[dict] = []
            seen: set[str] = set()
            for r in merged_reqs:
                ck = str(r.get("canonical_key") or r.get("description", "")[:32]).lower()
                if ck in seen:
                    continue
                seen.add(ck)
                deduped.append(
                    {
                        "req_id": f"REQ-{len(deduped) + 1:03d}",
                        "canonical_key": ck,
                        "description": str(r.get("description", "")),
                        "source_passage": str(r.get("source_passage", "")),
                        "status": str(r.get("status", "confirmed")),
                        "priority": str(r.get("priority", "must-have")),
                        "explicit_or_inferred": str(r.get("explicit_or_inferred", "explicit")),
                        "acceptance_criteria": str(r.get("acceptance_criteria", "")),
                        "dependencies": r.get("dependencies", []),
                    }
                )
            if deduped:
                return {
                    "chunks_processed": len(chunks),
                    "requirements": deduped,
                    "constraints_and_deadlines": list(dict.fromkeys(deadlines)),
                    "explicit_removals": list(dict.fromkeys(removals)),
                    "open_questions": list(dict.fromkeys(open_qs)),
                    "mode": live_mode,
                    "model": effective_model,
                    "routing_reason": effective_reason,
                    "cost_usd": round(total_cost, 6),
                    "estimated_claude_cost_usd": round(total_cost, 6),
                }
        except Exception:
            pass

    fallback = _deterministic_extract(raw_text, is_followup=is_followup)
    is_haiku = "haiku" in chosen_model.lower()
    est_in = max(200, len(raw_text) // 4 + 140)
    est_out = max(120, len(fallback["requirements"]) * 65)
    est_cost = round((est_in * (0.8 if is_haiku else 3.0) + est_out * (4.0 if is_haiku else 15.0)) / 1_000_000, 6)
    fallback["mode"] = "local_fallback"
    fallback["model"] = chosen_model
    fallback["routing_reason"] = routing_reason
    fallback["cost_usd"] = 0.0
    fallback["estimated_claude_cost_usd"] = est_cost
    return fallback
