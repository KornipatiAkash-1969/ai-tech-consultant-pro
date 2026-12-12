# System Design (`DESIGN.md`)

## 1. The Business Problem

Software and SaaS agencies can build code quickly with modern AI tools, but client pricing has compressed toward ~\$200 retainers. To stay profitable, a small team must deliver 10x–20x more client work without adding headcount.

The bottleneck is no longer typing code—it is consultant time spent on three repetitive loops:
1. **Finding product answers** across hundreds of changing help articles and UI screenshots.
2. **Replying to customer emails** consistently without promising unauthorized refunds, prices, or timelines.
3. **Turning messy client calls** into exact scopes of work, realistic hour estimates, and change orders when requirements shift.

We built **AI Tech Consultant** as a modular platform where any software business can plug in its public help center (or custom markdown docs), customer inbox, and meeting transcripts.

---

## 2. Architecture & How the Three Tasks Connect

Task 1 is the single source of truth. Tasks 2 and 3 call Task 1 exclusively over HTTP (`TASK1_BASE_URL=http://127.0.0.1:8001`) and never access Task 1's SQLite database or retrieval code directly.

```mermaid
flowchart LR
    UI["SaaS Frontend (React + Vite :3000)"]
    KB["Task 1: Knowledge Brain (Python FastAPI :8001)"]
    INBOX["Task 2: Inbox Agent (TypeScript Express :8002)"]
    SCOPE["Task 3: Meeting to Scope (Python FastAPI :8003)"]
    HELP["Public Sitemap / Custom Docs + Screenshots"]
    CLAUDE["Claude Sonnet 4 & Claude 3.5 Haiku"]

    HELP -->|Polite batched crawl + Vision| KB
    UI -->|Chat, Ingestion, Escalations| KB
    UI -->|Email Triage, Draft Review, Rules| INBOX
    UI -->|Transcripts, SOW, Scope Diff| SCOPE
    INBOX -->|POST /query over HTTP| KB
    SCOPE -->|POST /query feasibility over HTTP| KB
    KB <-->|Routed inference| CLAUDE
    INBOX <-->|Haiku classify + Routed draft| CLAUDE
    SCOPE <-->|Multi-agent extraction & synthesis| CLAUDE
```

### Task 1 — Knowledge Brain (`task1-knowledge-brain`, Python)
- **Why:** Customer questions and scoping feasibility both depend on accurate, up-to-date product knowledge—including UI facts locked inside screenshots.
- **What:**
  - `ingestion/sitemap.py` + `ingestion/crawler.py`: Recursive `<sitemapindex>`/`<urlset>` parser with batched polite crawling (`batch_size`, `kb_crawl_delay_seconds=0.35s`, semaphore cap `3`), exponential backoff retries, stale-run recovery, SHA-256 content hashing, and daily diff sync (`added`, `updated`, `removed`, `unchanged`). Removed articles are deactivated in `articles`, `chunks`, and `chunks_fts` so they stop appearing immediately.
  - `multimodal/vision.py`: Extracts UI labels and descriptions from article screenshots using Claude Vision (`claude-3-5-haiku-20241022`) or verified asset metadata in fallback mode.
  - `retrieval/store.py` + `rag/qa.py`: Hybrid SQLite FTS5 BM25 + 256-dim stemmed/trigram vector cosine similarity + active versioned `expert_answers`. Queries that fail relevance (`<0.28`) or stemmed token coverage (`<0.25`) abstain honestly (`status: "insufficient_evidence"`) and create a deduplicated human escalation.
  - Custom KB support: `POST /articles/custom` lets any business index internal policies/SLAs; `DELETE /articles/{id}` removes them; `POST /escalations/{id}/deactivate` lets reviewers undo an expert answer.

### Task 2 — Inbox Agent (`task2-inbox-agent`, TypeScript Strict)
- **Why:** Support staff waste hours drafting repeat replies, yet blind auto-sending risks unauthorized refunds or false quotes.
- **What:**
  - `email/classifier.ts`: Sanitizes prompt-injection directives, redacts PII for logs, and classifies incoming mail into 7 categories (`how_to`, `troubleshooting`, `project_request`, `refund_cancellation`, `complaint`, `quote_request`, `follow_up`).
  - `knowledge-client/client.ts`: Calls Task 1 `POST /query` over HTTP. If Task 1 is offline, Task 2 degrades safely without inventing product facts.
  - `feedback/autonomy.ts`: Tracks consecutive unedited approvals per category using normalized text comparison (so editing text even when clicking "Approve" resets the streak to `0`). Only non-locked categories (`how_to`, `troubleshooting`, `follow_up`) can unlock `auto_send_enabled` at 20 consecutive unedited sends; `refund_cancellation`, `complaint`, `quote_request`, and `project_request` are permanently safety-locked.
  - `feedback/learning.ts`: Extracts a reversible `learned_rule` whenever a human edits or rejects a draft, injects active rules into subsequent drafts, and exposes `POST /learning/rules/:id/toggle` (undo) plus `POST /emails/:id/flag-quality-drop` (immediate autonomy revocation).

### Task 3 — Meeting to Scope of Work (`task3-meeting-to-scope`, Python)
- **Why:** Turning call transcripts into a SOW takes days when teams miss built-in product features or lose track of follow-up scope creep.
- **What:** A 5-agent sequential pipeline (`run_pipeline_for_transcript`):
  1. `transcript_analyst.py`: Chunks long transcripts with speaker/timestamp overlap (`max_chars=1800`, `overlap_lines=2`), extracts requirements + uncertainty (`unclear`), deadlines, and removals—supporting both seed patterns and general-purpose fallback NLP extraction for unseen transcripts.
  2. `feasibility_agent.py`: Calls Task 1 `POST /query` over HTTP for every requirement and classifies it as `existing_configuration`, `existing_with_limitation`, `potential_custom_dev`, or `needs_clarification`.
  3. `scope_agent.py`: Produces a 10-section SOW distinguishing native configuration from custom code.
  4. `estimation_agent.py`: Outputs Low / Likely / High task hour bounds plus 10–12% deployment overhead.
  5. `proposal_agent.py` + `scope_diff/comparator.py`: Computes pricing, compares follow-up transcripts against the approved baseline (`added`, `modified`, `removed`, `out_of_scope_flagged`, `hours_delta_likely`), and enforces a mandatory human approval gate (`POST /projects/{id}/send` returns `409 Conflict` until `POST /projects/{id}/approve` is recorded).

---

## 3. Features Chosen vs. Features Dropped

| Feature | Decision | Reason (Why Before What) |
| :--- | :--- | :--- |
| Polite batched sitemap diff + custom doc API | **Chosen** | Keeps KB fresh daily without overloading origin servers and supports internal SLAs. |
| SQLite + FTS5 + deterministic vector store | **Chosen** | Zero external infra; single-command startup; fast hybrid keyword + semantic search. |
| Closed-loop reversible `learned_rules` | **Chosen** | Human edits measurably improve the next draft and can be undone in one click. |
| Safety-locked categories + 409 approval gate | **Chosen** | Prevents unauthorized refunds, pricing promises, or unapproved client proposals. |
| Live Gmail IMAP/SMTP & Stripe refund execution | **Dropped** | Simulated outbox (`sent_emails`) avoids irreversible external side effects during evaluation. |
| Multi-tenant OAuth & Postgres/pgvector | **Dropped** | Over-engineering for a 4-day single-command build; schema cleanly migrates later. |

---

## 4. Model Choices & Routing

Claude is at the center of all three tasks, with explicit routing (`model="auto"`):
- **Claude 3.5 Haiku (`claude-3-5-haiku-20241022`)**: Used for screenshot UI extraction, email classification (`classifyEmail`), high-confidence direct KB lookups, low-risk `how_to` / `follow_up` email drafts, and multi-chunk transcript pre-extraction.
- **Claude Sonnet 4 (`claude-sonnet-4-20250514`)**: Used for policy/feasibility/multi-source KB synthesis, medium/high-risk email drafts (`complaint`, `refund_cancellation`, `quote_request`, `project_request`, `troubleshooting`), and precision requirement + follow-up scope-diff reasoning.
- **Why:** In our 25-case Task 1 benchmark, `auto` routing cut projected Claude API cost by **49.3%** (\$0.0694 vs \$0.1369 for all-Sonnet) with identical **100%** pass accuracy.

---

## 5. What Breaks & What We Would Build Next

- **What breaks today:**
  1. Without `ANTHROPIC_API_KEY`, services run in `local_fallback` mode: deterministic extraction and rule-based replies pass our benchmarks, but paraphrased unseen emails or complex multi-turn transcripts benefit significantly from live Claude synthesis.
  2. Live crawling of external sitemaps requires outbound network access and assumes standard `<img src>` screenshots without bot-challenge gates.
  3. Task 2's outbox is simulated (`sent_emails` table), not connected to live SMTP/Gmail.
- **What to build next:**
  1. Connect Task 2 to Gmail/HelpScout webhooks with real OAuth and human-in-the-loop Slack alerts.
  2. Add dense neural embeddings (or Voyage/Anthropic contextual retrieval) behind the existing `retrieval/store.py` interface for larger 5,000+ article KBs.
  3. Add Whisper audio transcription upload directly in Task 3 before `analyze_transcript`.
