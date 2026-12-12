from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import settings
from db.database import get_conn, init_db, json_dumps
from ingestion.crawler import deactivate_article_by_id, run_ingestion, upsert_custom_article
from ingestion.seed_corpus import ensure_seed_assets
from rag.qa import answer_question, create_escalation_record


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _daily_sync_loop() -> None:
    while True:
        await asyncio.sleep(86400)
        try:
            await run_ingestion(mode="daily_sync", max_pages=50)
        except Exception:
            pass


_BOOTSTRAPPED_DB: str | None = None


async def _ensure_initialized() -> None:
    global _BOOTSTRAPPED_DB
    if _BOOTSTRAPPED_DB == settings.kb_db_path:
        return
    init_db()
    ensure_seed_assets()
    with get_conn() as conn:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM articles WHERE is_active = 1").fetchone()["c"]
    if cnt == 0:
        await run_ingestion(mode="seed_corpus", max_pages=25)
    _BOOTSTRAPPED_DB = settings.kb_db_path


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await _ensure_initialized()
    sync_task = asyncio.create_task(_daily_sync_loop())
    try:
        yield
    finally:
        sync_task.cancel()


app = FastAPI(
    title="Task 1 — Knowledge Brain API",
    description="Shared multimodal RAG, sitemap crawler, and human escalation service for AI Tech Consultant.",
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


app.add_middleware(_StripPrefixMiddleware, prefix="/api/kb")

ensure_seed_assets()
screenshots_path = Path(settings.seed_assets_dir) / "screenshots"
try:
    screenshots_path.mkdir(parents=True, exist_ok=True)
except OSError:
    pass
if screenshots_path.exists():
    app.mount("/assets/screenshots", StaticFiles(directory=str(screenshots_path)), name="screenshots")


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    await _ensure_initialized()
    req_id = request.headers.get("x-request-id") or f"req-{uuid.uuid4().hex[:12]}"
    request.state.request_id = req_id
    response = await call_next(request)
    response.headers["x-request-id"] = req_id
    return response


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=12)
    model: str | None = None
    auto_escalate: bool = True
    context: dict | None = None


class IngestionRunRequest(BaseModel):
    mode: Literal["seed_corpus", "live_sitemap", "daily_sync"] = "seed_corpus"
    max_pages: int = Field(default=20, ge=1, le=200)
    sitemap_url: str | None = None
    batch_size: int = Field(default=10, ge=1, le=50)


class CustomArticleRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    body_markdown: str = Field(..., min_length=20, max_length=25000)
    category: str = Field(default="Custom Knowledge", min_length=2, max_length=80)
    url: str | None = None


class EscalationCreateRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    reason: str = Field(..., min_length=3, max_length=500)
    context: dict | None = None
    retrieved_evidence: list[dict] = Field(default_factory=list)


class EscalationResolveRequest(BaseModel):
    answer: str = Field(..., min_length=5, max_length=5000)
    approved_by: str = Field(default="Senior Tech Consultant", min_length=2, max_length=120)
    supporting_urls: list[str] = Field(default_factory=list)
    scope_note: str = Field(default="", max_length=500)
    expires_at: str | None = None


def _verify_optional_token(authorization: str | None) -> None:
    if not settings.kb_api_token or not authorization:
        return
    if authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token != settings.kb_api_token:
            raise HTTPException(status_code=401, detail="Invalid API token")


@app.get("/health")
async def health():
    with get_conn() as conn:
        article_count = conn.execute("SELECT COUNT(*) AS c FROM articles WHERE is_active = 1").fetchone()["c"]
        chunk_count = conn.execute("SELECT COUNT(*) AS c FROM chunks WHERE is_active = 1").fetchone()["c"]
        image_count = conn.execute("SELECT COUNT(*) AS c FROM article_images").fetchone()["c"]
        open_esc = conn.execute("SELECT COUNT(*) AS c FROM escalations WHERE status = 'open'").fetchone()["c"]
    return {
        "status": "ok",
        "service": "task1-knowledge-brain",
        "mode": settings.active_llm_mode,
        "primary_model": settings.claude_primary_model,
        "fast_model": settings.claude_fast_model,
        "active_articles": article_count,
        "active_chunks": chunk_count,
        "indexed_images": image_count,
        "open_escalations": open_esc,
    }


@app.post("/query")
async def query_knowledge(
    body: QueryRequest,
    request: Request,
    authorization: str | None = Header(default=None),
):
    _verify_optional_token(authorization)
    return await answer_question(
        question=body.question,
        request_id=request.state.request_id,
        top_k=body.top_k,
        model_override=body.model,
        auto_escalate=body.auto_escalate,
        context=body.context,
    )


@app.post("/ingestion/run")
async def trigger_ingestion(
    body: IngestionRunRequest,
    authorization: str | None = Header(default=None),
):
    _verify_optional_token(authorization)
    try:
        return await run_ingestion(
            mode=body.mode,
            max_pages=body.max_pages,
            sitemap_url=body.sitemap_url,
            batch_size=body.batch_size,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ingestion failed: {exc}") from exc


@app.get("/ingestion/status")
async def ingestion_status():
    with get_conn() as conn:
        runs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM ingestion_runs ORDER BY started_at DESC LIMIT 10"
            ).fetchall()
        ]
        manifest_counts = {
            r["status"]: r["cnt"]
            for r in conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM crawl_manifest GROUP BY status"
            ).fetchall()
        }
        failed_urls = [
            dict(r)
            for r in conn.execute(
                "SELECT url, attempts, last_error, updated_at FROM crawl_manifest WHERE status = 'failed' LIMIT 20"
            ).fetchall()
        ]
    return {
        "latest_runs": runs,
        "manifest_summary": manifest_counts,
        "failed_urls": failed_urls,
        "sitemap_url": settings.kb_sitemap_url,
    }


@app.get("/articles")
async def list_articles(category: str | None = None, limit: int = 50):
    with get_conn() as conn:
        if category:
            rows = conn.execute(
                """
                SELECT a.id, a.url, a.title, a.category, a.lastmod, a.updated_at,
                       (SELECT COUNT(*) FROM article_images i WHERE i.article_id = a.id) AS image_count,
                       (SELECT COUNT(*) FROM chunks c WHERE c.article_id = a.id AND c.is_active = 1) AS chunk_count
                FROM articles a
                WHERE a.is_active = 1 AND lower(a.category) = lower(?)
                ORDER BY a.title
                LIMIT ?
                """,
                (category, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.id, a.url, a.title, a.category, a.lastmod, a.updated_at,
                       (SELECT COUNT(*) FROM article_images i WHERE i.article_id = a.id) AS image_count,
                       (SELECT COUNT(*) FROM chunks c WHERE c.article_id = a.id AND c.is_active = 1) AS chunk_count
                FROM articles a
                WHERE a.is_active = 1
                ORDER BY a.title
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return {"articles": [dict(r) for r in rows]}


@app.post("/articles/custom")
async def create_custom_article(
    body: CustomArticleRequest,
    authorization: str | None = Header(default=None),
):
    _verify_optional_token(authorization)
    return await upsert_custom_article(
        title=body.title,
        body_markdown=body.body_markdown,
        category=body.category,
        url=body.url,
    )


@app.delete("/articles/{article_id}")
async def remove_article(
    article_id: str,
    authorization: str | None = Header(default=None),
):
    _verify_optional_token(authorization)
    ok = deactivate_article_by_id(article_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Active article not found")
    return {"article_id": article_id, "is_active": False}


@app.get("/articles/{article_id}")
async def get_article(article_id: str):
    with get_conn() as conn:
        art = conn.execute("SELECT * FROM articles WHERE id = ?", (article_id,)).fetchone()
        if not art:
            raise HTTPException(status_code=404, detail="Article not found")
        imgs = [
            dict(r)
            for r in conn.execute("SELECT * FROM article_images WHERE article_id = ?", (article_id,)).fetchall()
        ]
    data = dict(art)
    data["headings"] = json.loads(data.pop("headings_json", "[]"))
    data["tables"] = json.loads(data.pop("tables_json", "[]"))
    data["images"] = imgs
    return data


@app.get("/escalations")
async def list_escalations(status: str | None = None):
    with get_conn() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM escalations WHERE status = ? ORDER BY created_at DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM escalations ORDER BY created_at DESC"
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["context"] = json.loads(item.pop("context_json", "{}"))
            item["retrieved_evidence"] = json.loads(item.pop("retrieved_evidence_json", "[]"))
            answers = [
                dict(a)
                for a in conn.execute(
                    "SELECT * FROM expert_answers WHERE escalation_id = ? ORDER BY version DESC",
                    (r["id"],),
                ).fetchall()
            ]
            for ans in answers:
                ans["supporting_urls"] = json.loads(ans.pop("supporting_urls_json", "[]"))
            item["expert_answers"] = answers
            out.append(item)
    return {"escalations": out}


@app.post("/escalations")
async def create_escalation(body: EscalationCreateRequest):
    esc_id = create_escalation_record(
        question=body.question,
        reason=body.reason,
        evidence=body.retrieved_evidence,
        context=body.context,
    )
    return {"escalation_id": esc_id, "status": "open"}


@app.post("/escalations/{escalation_id}/resolve")
async def resolve_escalation(escalation_id: str, body: EscalationResolveRequest):
    now = _now_iso()
    with get_conn() as conn:
        esc = conn.execute("SELECT * FROM escalations WHERE id = ?", (escalation_id,)).fetchone()
        if not esc:
            raise HTTPException(status_code=404, detail="Escalation not found")
        max_ver_row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS mv FROM expert_answers WHERE escalation_id = ?",
            (escalation_id,),
        ).fetchone()
        next_ver = int(max_ver_row["mv"]) + 1
        conn.execute(
            "UPDATE expert_answers SET is_active = 0 WHERE escalation_id = ?",
            (escalation_id,),
        )
        ans_id = f"exp-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """
            INSERT INTO expert_answers (id, escalation_id, answer, supporting_urls_json, approved_by, scope_note, expires_at, version, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                ans_id,
                escalation_id,
                body.answer,
                json_dumps(body.supporting_urls),
                body.approved_by,
                body.scope_note,
                body.expires_at,
                next_ver,
                now,
            ),
        )
        conn.execute(
            "UPDATE escalations SET status = 'resolved', resolved_at = ? WHERE id = ?",
            (now, escalation_id),
        )
    return {
        "escalation_id": escalation_id,
        "expert_answer_id": ans_id,
        "version": next_ver,
        "status": "resolved",
    }


@app.post("/escalations/{escalation_id}/deactivate")
async def deactivate_escalation_answer(escalation_id: str):
    """Undo/deactivate an expert answer so it stops influencing retrieval."""
    with get_conn() as conn:
        esc = conn.execute("SELECT * FROM escalations WHERE id = ?", (escalation_id,)).fetchone()
        if not esc:
            raise HTTPException(status_code=404, detail="Escalation not found")
        conn.execute("UPDATE expert_answers SET is_active = 0 WHERE escalation_id = ?", (escalation_id,))
        conn.execute("UPDATE escalations SET status = 'open', resolved_at = NULL WHERE id = ?", (escalation_id,))
    return {"escalation_id": escalation_id, "status": "open", "expert_answers_active": False}


@app.get("/audit/logs")
async def get_audit_logs(limit: int = 40):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM query_audit_logs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    logs = []
    for r in rows:
        item = dict(r)
        item["sources"] = json.loads(item.pop("sources_json", "[]"))
        logs.append(item)
    return {"logs": logs}
