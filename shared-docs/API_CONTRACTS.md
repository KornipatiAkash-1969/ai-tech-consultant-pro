# Shared Service API Contracts

## Architectural Rule
**Task 1 (Knowledge Brain)** is the single source of truth for help-center knowledge, screenshot descriptions, citations, and human escalations.
**Task 2 (Inbox Agent)** and **Task 3 (Meeting to Scope)** consume Task 1 exclusively over HTTP (`TASK1_BASE_URL=http://127.0.0.1:8001`) and never access Task 1's SQLite database or crawling/RAG modules directly.

---

## Task 1 — Knowledge Brain (`:8001`)
OpenAPI interactive docs: `http://127.0.0.1:8001/docs` (optional `Authorization: Bearer <KB_API_TOKEN>` on write/query routes when configured).

- `GET /health` — Service health, active article/chunk/image counts, open escalation count, and live/fallback mode.
- `POST /query` — `{ question, top_k?, model? ("auto" | "claude-sonnet-4-20250514" | "claude-3-5-haiku-20241022"), auto_escalate?, context? }` -> `{ request_id, answer, status: "answered" | "insufficient_evidence", sources, image_references, confidence, needs_human, escalation_id, mode, model, routing_reason, injection_detected, latency_ms, cost_usd, estimated_claude_cost_usd }`.
- `POST /ingestion/run` — `{ mode: "seed_corpus" | "live_sitemap" | "daily_sync", max_pages?, sitemap_url?, batch_size? }` -> `{ run_id, status, total_discovered, added, updated, removed, unchanged, failed, notes }`.
- `GET /ingestion/status` — Latest runs (with interrupted-run recovery), manifest status counts, failed URLs.
- `GET /articles`, `GET /articles/{id}`, `POST /articles/custom`, `DELETE /articles/{id}` — Active ingested articles, custom markdown document ingestion, and deactivation.
- `GET /escalations`, `POST /escalations`, `POST /escalations/{id}/resolve`, `POST /escalations/{id}/deactivate` — Human expert escalation queue, versioned expert answers, and undo/deactivation.
- `GET /audit/logs` — Request-ID tracked query history.

## Task 2 — Inbox Agent (`:8002`, TypeScript)
- `GET /health` — Health + live reachability check of Task 1.
- `GET /emails?status=&category=&split=` & `POST /emails` — Queue management (seeded with 50 realistic emails across 7 categories).
- `GET /emails/:id` — Full email thread, drafts, review actions, and simulated/autonomous outbox records.
- `POST /emails/:id/draft` — `{ model? ("auto" | ...) }`: classifies via Haiku, queries Task 1 API, applies active `learned_rules`, generates structured draft, and dispatches to `autonomous_outbox` when category autonomy is enabled & low-risk.
- `POST /emails/:id/review` — `{ action: "approve_send" | "edit_send" | "reject" | "escalate", final_reply?, correction_reason?, reviewer?, idempotency_key? }` -> updates 20-streak counter and extracts reversible `learned_rule` on edits.
- `POST /emails/:id/flag-quality-drop` — Immediately revokes category autonomy and resets streak counter on post-send quality drop.
- `GET /autonomy` & `POST /autonomy/:category/toggle` — 20-consecutive-unedited-approval tracker + safety locks (`refund_cancellation`, `complaint`, `quote_request`, `project_request`).
- `GET /learning/rules` & `POST /learning/rules/:id/toggle` — Inspect and undo/re-enable learned human-feedback rules.
- `GET /feedback/analytics`, `GET /prompts`, `POST /prompts`, `POST /prompts/:version/activate`.

## Task 3 — Meeting to Scope (`:8003`, Python)
- `GET /health` — Health + live reachability check of Task 1.
- `GET /projects`, `POST /projects`, `GET /projects/{id}` — Project, transcript, version history, and audit trail.
- `POST /projects/{id}/transcripts` — Upload new or follow-up transcript.
- `POST /projects/{id}/generate` — Multi-agent pipeline (Analyst -> Task 1 Feasibility -> 10-Section SOW -> Low/Likely/High Estimates -> Proposal -> Baseline Scope Diff).
- `POST /projects/{id}/approve` — Lock approved baseline version.
- `POST /projects/{id}/send` — Enforces mandatory human approval (returns `409 Conflict` if unapproved).
