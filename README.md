# AI Tech Consultant

> **End-to-end AI Tech Consultant platform for software & SaaS agencies:** a multimodal Python Knowledge Brain API (`:8001`), a TypeScript Inbox Agent with closed-loop edit learning & 20-streak safety governance (`:8002`), and a multi-agent Meeting-to-Scope & Baseline-Diff pipeline (`:8003`), unified in a pure-white responsive React dashboard (`:3000`).

**Live Deployment:** https://ai-tech-consultant-pro.vercel.app

## Architecture

| Folder | Language | Port | Purpose |
| :--- | :--- | :--- | :--- |
| `task1-knowledge-brain` | Python (FastAPI) | `8001` | Polite sitemap crawler, multimodal screenshot parser, hybrid FTS5 + vector RAG, custom doc upload, and human escalation queue |
| `task2-inbox-agent` | TypeScript (Express, strict) | `8002` | Email classifier, Task 1 HTTP client, closed-loop edit learning, 20-streak autonomy tracker, and safety locks |
| `task3-meeting-to-scope` | Python (FastAPI) | `8003` | 5-agent transcript-to-SOW pipeline, Task 1 feasibility checks, Low/Likely/High estimates, baseline diffing, and human approval gate |
| `frontend` | TypeScript (React 19 + Vite) | `3000` | Unified 5-screen SaaS command center (`Overview`, `Knowledge`, `Inbox`, `Scope`, `Evals`) |
| `shared-docs` | Markdown | — | Single-source HTTP API contracts (`shared-docs/API_CONTRACTS.md`) |

## One-Command Local Run

**Prerequisites:** Python 3.11+ (`pip install -r requirements.txt`) and Node.js 22+ (`node:sqlite`). Copy `.env.example` to `.env` and optionally set `ANTHROPIC_API_KEY` (primary Claude Sonnet 4 / Haiku 3.5) or `GEMINI_API_KEY` (secondary live fallback). Without a key, all services run in deterministic local fallback mode.

```powershell
.\scripts\run.ps1         # Windows PowerShell (or ./scripts/run.sh on macOS/Linux)
.\scripts\run.ps1 -Test   # Unit tests + TypeScript checks + Vite production build
.\scripts\run.ps1 -Eval   # 74-case multi-model evaluation benchmark
```

## Deploy to Cloud

- **Vercel Services (`vercel.json` — Live at [ai-tech-consultant-pro.vercel.app](https://ai-tech-consultant-pro.vercel.app)):** Deploys `frontend` (Vite), `task1` & `task3` (FastAPI), and `task2` (Node 24 container) together behind `/api/kb`, `/api/inbox`, and `/api/scope` with `TASK1_BASE_URL` service bindings.
- **Render Blueprint (1 click):** Push to GitHub and in Render click **New + -> Blueprint**, select this repo (`render.yaml`), and set `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` when prompted. Render deploys all 3 APIs + the static UI automatically.
- **Docker Compose (VPS / Local):** Run `docker compose up --build` (uses per-service `Dockerfile`s with persistent volumes).

## Further Reading

- [DESIGN.md](DESIGN.md) · [EVALS.md](EVALS.md) · [AI_LOG.md](AI_LOG.md) · [shared-docs/API_CONTRACTS.md](shared-docs/API_CONTRACTS.md)
