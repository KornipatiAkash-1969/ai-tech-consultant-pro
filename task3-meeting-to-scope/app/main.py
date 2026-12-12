from __future__ import annotations

import json
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agents.estimation_agent import estimate_tasks
from agents.feasibility_agent import check_requirements_feasibility
from agents.proposal_agent import generate_proposal
from agents.scope_agent import generate_scope_of_work
from agents.transcript_analyst import analyze_transcript
from app.config import settings
from db.database import get_conn, init_db, json_dumps
from scope_diff.comparator import compare_against_baseline
from transcripts.seed_transcripts import SEED_MEETINGS


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def seed_projects_if_empty(db_path: str | None = None) -> None:
    with get_conn(db_path) as conn:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM projects").fetchone()["c"]
        if cnt > 0:
            return
        now = _now_iso()
        seen_projects: set[str] = set()
        for item in SEED_MEETINGS:
            pid = item["project_id"]
            if pid not in seen_projects:
                seen_projects.add(pid)
                conn.execute(
                    """
                    INSERT INTO projects (id, name, client_name, status, approved_baseline_version, hourly_rate, currency, tax_rate, created_at, updated_at)
                    VALUES (?, ?, ?, 'draft', 0, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        item["project_name"],
                        item["client_name"],
                        settings.default_hourly_rate,
                        settings.default_currency,
                        settings.default_tax_rate,
                        now,
                        now,
                    ),
                )
            conn.execute(
                """
                INSERT INTO transcripts (id, project_id, meeting_label, meeting_date, is_followup, raw_text, chunks_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    item["transcript_id"],
                    pid,
                    item["meeting_label"],
                    item["meeting_date"],
                    1 if item["is_followup"] else 0,
                    item["raw_text"],
                    now,
                ),
            )


_BOOTSTRAPPED_SCOPE_DB: str | None = None


def _ensure_initialized() -> None:
    global _BOOTSTRAPPED_SCOPE_DB
    if _BOOTSTRAPPED_SCOPE_DB == settings.scope_db_path:
        return
    init_db()
    seed_projects_if_empty()
    _BOOTSTRAPPED_SCOPE_DB = settings.scope_db_path


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ensure_initialized()
    yield


app = FastAPI(
    title="Task 3 — Meeting to Scope of Work API",
    description="Multi-agent transcript analyst, Task 1 feasibility checker, estimator, proposal generator, and baseline scope-diff service.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class _StripPrefixMiddleware:
    """Strip optional gateway prefix when invoked through a shared reverse proxy."""

    def __init__(self, app_instance, prefix: str) -> None:
        self.app_instance = app_instance
        self.prefix = prefix.rstrip("/")

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") in ("http", "websocket"):
            path = scope.get("path", "")
            if path == self.prefix or path.startswith(self.prefix + "/"):
                stripped = path[len(self.prefix) :] or "/"
                scope = dict(scope)
                scope["path"] = stripped
                scope["raw_path"] = stripped.encode("utf-8")
        await self.app_instance(scope, receive, send)


app.add_middleware(_StripPrefixMiddleware, prefix="/api/scope")


@app.middleware("http")
async def ensure_scope_db_ready(request, call_next):
    _ensure_initialized()
    return await call_next(request)


class CreateProjectRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=200)
    client_name: str = Field(..., min_length=2, max_length=150)
    hourly_rate: float = Field(default=125.0, ge=10.0, le=1000.0)
    currency: str = Field(default="USD", min_length=3, max_length=6)
    tax_rate: float = Field(default=0.0, ge=0.0, le=0.5)


class UploadTranscriptRequest(BaseModel):
    meeting_label: str = Field(..., min_length=3, max_length=160)
    meeting_date: str = Field(..., min_length=4, max_length=32)
    is_followup: bool = False
    raw_text: str = Field(..., min_length=20, max_length=50000)


class GenerateScopeRequest(BaseModel):
    transcript_id: str | None = None
    model: str | None = None
    hourly_rate: float | None = Field(default=None, ge=10.0, le=1000.0)


class ApproveVersionRequest(BaseModel):
    version_id: str | None = None
    reviewer: str = Field(default="Principal Solutions Architect", min_length=2, max_length=120)
    notes: str = Field(default="Reviewed scope, feasibility, estimates, and exclusions.", max_length=500)


async def run_pipeline_for_transcript(
    project_id: str,
    transcript_id: str,
    model_override: str | None = None,
    hourly_rate_override: float | None = None,
    kb_base_url: str | None = None,
    db_path: str | None = None,
) -> dict:
    started = time.perf_counter()
    with get_conn(db_path) as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        tr = conn.execute(
            "SELECT * FROM transcripts WHERE id = ? AND project_id = ?",
            (transcript_id, project_id),
        ).fetchone()
        if not tr:
            raise HTTPException(status_code=404, detail="Transcript not found for project")

        # Load approved baseline if this is a follow-up or a baseline exists
        baseline_row = None
        if proj["approved_baseline_version"] > 0:
            baseline_row = conn.execute(
                "SELECT * FROM project_versions WHERE project_id = ? AND version_number = ?",
                (project_id, proj["approved_baseline_version"]),
            ).fetchone()

        max_ver = conn.execute(
            "SELECT COALESCE(MAX(version_number), 0) AS mv FROM project_versions WHERE project_id = ?",
            (project_id,),
        ).fetchone()["mv"]
        next_ver = int(max_ver) + 1

    analysis = await analyze_transcript(
        raw_text=tr["raw_text"],
        is_followup=bool(tr["is_followup"]),
        model_override=model_override,
    )
    feasibility = await check_requirements_feasibility(
        analysis["requirements"],
        kb_base_url=kb_base_url,
    )
    sow = generate_scope_of_work(
        project_name=proj["name"],
        client_name=proj["client_name"],
        analysis=analysis,
        feasibility_list=feasibility,
    )
    estimates = estimate_tasks(analysis["requirements"], feasibility)

    scope_diff = None
    if baseline_row is not None:
        base_reqs = json.loads(baseline_row["requirements_json"])
        base_est = json.loads(baseline_row["estimates_json"])
        base_sow = json.loads(baseline_row["sow_json"])
        base_deadlines = [
            x for x in base_sow.get("assumptions_and_dependencies", [])
            if any(w in x.lower() for w in ("december", "weeks", "deadline", "target launch", "timeline"))
        ]
        scope_diff = compare_against_baseline(
            baseline_version=int(baseline_row["version_number"]),
            baseline_reqs=base_reqs,
            baseline_estimates=base_est,
            baseline_deadlines=base_deadlines,
            new_reqs=analysis["requirements"],
            new_estimates=estimates,
            new_deadlines=analysis.get("constraints_and_deadlines", []),
            explicit_removals=analysis.get("explicit_removals", []),
        )

    rate = hourly_rate_override if hourly_rate_override is not None else float(proj["hourly_rate"])
    proposal = generate_proposal(
        project_name=proj["name"],
        client_name=proj["client_name"],
        sow=sow,
        estimates=estimates,
        hourly_rate=rate,
        currency=proj["currency"],
        tax_rate=float(proj["tax_rate"]),
        scope_diff=scope_diff,
    )

    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    version_id = f"VER-{uuid.uuid4().hex[:10]}"
    now = _now_iso()

    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE transcripts SET chunks_count = ? WHERE id = ?",
            (analysis["chunks_processed"], transcript_id),
        )
        conn.execute(
            """
            INSERT INTO project_versions (
                id, project_id, transcript_id, version_number, requirements_json,
                feasibility_json, sow_json, estimates_json, proposal_json, scope_diff_json,
                approval_status, model, mode, latency_ms, cost_usd, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_approval', ?, ?, ?, ?, ?)
            """,
            (
                version_id,
                project_id,
                transcript_id,
                next_ver,
                json_dumps(analysis["requirements"]),
                json_dumps(feasibility),
                json_dumps(sow),
                json_dumps(estimates),
                json_dumps(proposal),
                json_dumps(scope_diff) if scope_diff else None,
                analysis["model"],
                analysis["mode"],
                latency_ms,
                analysis["cost_usd"],
                now,
            ),
        )
        conn.execute(
            "UPDATE projects SET status = 'pending_approval', updated_at = ? WHERE id = ?",
            (now, project_id),
        )

    return {
        "version_id": version_id,
        "version_number": next_ver,
        "project_id": project_id,
        "transcript_id": transcript_id,
        "approval_status": "pending_approval",
        "requirements": analysis["requirements"],
        "feasibility": feasibility,
        "sow": sow,
        "estimates": estimates,
        "proposal": proposal,
        "scope_diff": scope_diff,
        "model": analysis["model"],
        "mode": analysis["mode"],
        "latency_ms": latency_ms,
        "cost_usd": analysis["cost_usd"],
    }


@app.get("/health")
async def health():
    kb_reachable = False
    kb_error = None
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{settings.task1_base_url}/health")
            kb_reachable = r.status_code == 200
            if not kb_reachable:
                kb_error = f"HTTP {r.status_code}"
    except Exception as exc:
        kb_error = str(exc)

    with get_conn() as conn:
        proj_cnt = conn.execute("SELECT COUNT(*) AS c FROM projects").fetchone()["c"]
        tr_cnt = conn.execute("SELECT COUNT(*) AS c FROM transcripts").fetchone()["c"]
        ver_cnt = conn.execute("SELECT COUNT(*) AS c FROM project_versions").fetchone()["c"]

    return {
        "status": "ok",
        "service": "task3-meeting-to-scope",
        "mode": settings.active_llm_mode,
        "knowledge_brain_reachable": kb_reachable,
        "knowledge_brain_error": kb_error,
        "projects": proj_cnt,
        "transcripts": tr_cnt,
        "generated_versions": ver_cnt,
    }


@app.get("/projects")
async def list_projects():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY id ASC").fetchall()
        out = []
        for p in rows:
            item = dict(p)
            item["transcript_count"] = conn.execute(
                "SELECT COUNT(*) AS c FROM transcripts WHERE project_id = ?", (p["id"],)
            ).fetchone()["c"]
            item["version_count"] = conn.execute(
                "SELECT COUNT(*) AS c FROM project_versions WHERE project_id = ?", (p["id"],)
            ).fetchone()["c"]
            out.append(item)
    return {"projects": out}


@app.post("/projects")
async def create_project(body: CreateProjectRequest):
    pid = f"PRJ-{uuid.uuid4().hex[:6].upper()}"
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO projects (id, name, client_name, status, approved_baseline_version, hourly_rate, currency, tax_rate, created_at, updated_at)
            VALUES (?, ?, ?, 'draft', 0, ?, ?, ?, ?, ?)
            """,
            (pid, body.name, body.client_name, body.hourly_rate, body.currency, body.tax_rate, now, now),
        )
        created = dict(conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone())
    return {"project": created}


@app.get("/projects/{project_id}")
async def get_project(project_id: str):
    with get_conn() as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        transcripts = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM transcripts WHERE project_id = ? ORDER BY meeting_date ASC, created_at ASC",
                (project_id,),
            ).fetchall()
        ]
        versions = []
        for vr in conn.execute(
            "SELECT * FROM project_versions WHERE project_id = ? ORDER BY version_number DESC",
            (project_id,),
        ).fetchall():
            v = dict(vr)
            v["requirements"] = json.loads(v.pop("requirements_json"))
            v["feasibility"] = json.loads(v.pop("feasibility_json"))
            v["sow"] = json.loads(v.pop("sow_json"))
            v["estimates"] = json.loads(v.pop("estimates_json"))
            v["proposal"] = json.loads(v.pop("proposal_json"))
            sd = v.pop("scope_diff_json")
            v["scope_diff"] = json.loads(sd) if sd else None
            versions.append(v)
        audits = [
            dict(a)
            for a in conn.execute(
                "SELECT * FROM approval_audit_logs WHERE project_id = ? ORDER BY created_at DESC",
                (project_id,),
            ).fetchall()
        ]
    return {"project": dict(proj), "transcripts": transcripts, "versions": versions, "audit_logs": audits}


@app.post("/projects/{project_id}/transcripts")
async def add_transcript(project_id: str, body: UploadTranscriptRequest):
    tid = f"TR-{uuid.uuid4().hex[:8].upper()}"
    now = _now_iso()
    with get_conn() as conn:
        proj = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        conn.execute(
            """
            INSERT INTO transcripts (id, project_id, meeting_label, meeting_date, is_followup, raw_text, chunks_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (tid, project_id, body.meeting_label, body.meeting_date, 1 if body.is_followup else 0, body.raw_text, now),
        )
        created = dict(conn.execute("SELECT * FROM transcripts WHERE id = ?", (tid,)).fetchone())
    return {"transcript": created}


@app.post("/projects/{project_id}/generate")
async def generate_project_scope(project_id: str, body: GenerateScopeRequest):
    with get_conn() as conn:
        if body.transcript_id:
            tid = body.transcript_id
        else:
            latest_tr = conn.execute(
                "SELECT id FROM transcripts WHERE project_id = ? ORDER BY meeting_date DESC, created_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            if not latest_tr:
                raise HTTPException(status_code=400, detail="Project has no transcripts yet")
            tid = latest_tr["id"]

    return await run_pipeline_for_transcript(
        project_id=project_id,
        transcript_id=tid,
        model_override=body.model,
        hourly_rate_override=body.hourly_rate,
    )


@app.post("/projects/{project_id}/approve")
async def approve_project_version(project_id: str, body: ApproveVersionRequest):
    now = _now_iso()
    with get_conn() as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        if body.version_id:
            ver = conn.execute(
                "SELECT * FROM project_versions WHERE id = ? AND project_id = ?",
                (body.version_id, project_id),
            ).fetchone()
        else:
            ver = conn.execute(
                "SELECT * FROM project_versions WHERE project_id = ? ORDER BY version_number DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        if not ver:
            raise HTTPException(status_code=400, detail="No generated scope version to approve")

        conn.execute(
            "UPDATE project_versions SET approval_status = 'approved', approved_by = ?, approved_at = ? WHERE id = ?",
            (body.reviewer, now, ver["id"]),
        )
        conn.execute(
            "UPDATE projects SET status = 'approved', approved_baseline_version = ?, updated_at = ? WHERE id = ?",
            (ver["version_number"], now, project_id),
        )
        conn.execute(
            """
            INSERT INTO approval_audit_logs (id, project_id, version_id, action, actor, notes, created_at)
            VALUES (?, ?, ?, 'approved_baseline', ?, ?, ?)
            """,
            (f"AUD-{uuid.uuid4().hex[:8]}", project_id, ver["id"], body.reviewer, body.notes, now),
        )
    return {
        "project_id": project_id,
        "approved_version_id": ver["id"],
        "approved_baseline_version": ver["version_number"],
        "approved_by": body.reviewer,
        "approved_at": now,
    }


@app.post("/projects/{project_id}/send")
async def send_proposal_to_client(project_id: str, version_id: str | None = None):
    now = _now_iso()
    with get_conn() as conn:
        if version_id:
            ver = conn.execute(
                "SELECT * FROM project_versions WHERE id = ? AND project_id = ?",
                (version_id, project_id),
            ).fetchone()
        else:
            ver = conn.execute(
                "SELECT * FROM project_versions WHERE project_id = ? ORDER BY version_number DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        if not ver:
            raise HTTPException(status_code=404, detail="Proposal version not found")
        if ver["approval_status"] != "approved":
            raise HTTPException(
                status_code=409,
                detail="Human approval is required before sending this proposal to the client.",
            )
        conn.execute(
            "UPDATE project_versions SET sent_to_client_at = ? WHERE id = ?",
            (now, ver["id"]),
        )
        conn.execute(
            """
            INSERT INTO approval_audit_logs (id, project_id, version_id, action, actor, notes, created_at)
            VALUES (?, ?, ?, 'sent_to_client_simulated', 'System', 'Proposal passed approval gate and dispatched.', ?)
            """,
            (f"AUD-{uuid.uuid4().hex[:8]}", project_id, ver["id"], now),
        )
    return {"sent": True, "version_id": ver["id"], "sent_at": now}
