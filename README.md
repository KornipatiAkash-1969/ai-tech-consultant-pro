# AI Tech Consultant

An end-to-end AI Tech Consultant platform for software and SaaS agencies. One shared **Knowledge Brain** API powers a **Customer Inbox Agent** and a **Meeting-to-Scope Pipeline**, wrapped in a single web dashboard.

## What Each Folder Does

| Folder | Language | Port | Purpose |
| :--- | :--- | :--- | :--- |
| `task1-knowledge-brain` | Python (FastAPI) | `8001` | Polite sitemap crawler, multimodal screenshot parser, hybrid FTS5 + vector RAG, custom doc upload, and human escalation queue |
| `task2-inbox-agent` | TypeScript (Express, strict) | `8002` | Email classifier, Task 1 HTTP client, closed-loop edit learning, 20-streak autonomy tracker, and safety locks |
| `task3-meeting-to-scope` | Python (FastAPI) | `8003` | 5-agent transcript-to-SOW pipeline, Task 1 feasibility checks, Low/Likely/High estimates, baseline diffing, and human approval gate |
| `frontend` | TypeScript (React 19 + Vite) | `3000` | Unified 5-screen SaaS command center (`Overview`, `Knowledge`, `Inbox`, `Scope`, `Evals`) |
| `shared-docs` | Markdown | — | Single-source HTTP API contracts (`shared-docs/API_CONTRACTS.md`) |

## Prerequisites

- **Python 3.11+** (`pip install -r requirements.txt`)
- **Node.js 22+** (uses built-in `node:sqlite`)
- Optional: Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY` for live Claude Sonnet 4 / Haiku 3.5 inference. Without a key, all services run in deterministic local fallback mode.

## One-Command Run

**Windows (PowerShell):**
```powershell
.\scripts\run.ps1
```

**macOS / Linux:**
```bash
./scripts/run.sh
```

Then open:
- SaaS Dashboard: `http://127.0.0.1:3000`
- Task 1 Swagger Docs: `http://127.0.0.1:8001/docs`
- Task 2 Health: `http://127.0.0.1:8002/health`
- Task 3 Swagger Docs: `http://127.0.0.1:8003/docs`

## Tests & Evaluations

```powershell
.\scripts\run.ps1 -Test   # Runs Task 1 pytest, Task 2 tsc + tests, Task 3 pytest, Frontend build
.\scripts\run.ps1 -Eval   # Launches Task 1 and runs 74 eval cases across all 3 tasks
```

## Further Reading

- [DESIGN.md](DESIGN.md) — Business problem, architecture diagram, model routing, and tradeoffs
- [EVALS.md](EVALS.md) — Measured quality, latency, and cost across 74 test cases
- [AI_LOG.md](AI_LOG.md) — Key engineering prompts and rejected AI output log
- [shared-docs/API_CONTRACTS.md](shared-docs/API_CONTRACTS.md) — Endpoint schemas for Task 1, 2, and 3
