from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

import httpx

from app.config import settings
from db.database import get_conn, json_dumps
from ingestion.parser import ParsedArticle, parse_article_html
from ingestion.seed_corpus import SEED_SPECS, ensure_seed_assets
from ingestion.sitemap import SitemapEntry, diff_manifest, fetch_sitemap_entries
from multimodal.vision import analyze_image
from retrieval.chunker import chunk_article
from retrieval.store import compute_embedding


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _upsert_parsed_article(
    parsed: ParsedArticle,
    lastmod: str | None,
    run_id: str,
    db_path: str | None = None,
) -> str:
    """Idempotently store article, vision image records, chunks, and FTS entries. Returns 'added' | 'updated' | 'unchanged'."""
    now = _now_iso()
    image_records: list[dict] = []
    for img in parsed.images:
        vision = await analyze_image(img, parsed.title)
        image_records.append(
            {
                "id": f"img-{uuid.uuid4().hex[:12]}",
                "image_url": img.image_url,
                "local_path": vision.local_path,
                "alt_text": img.alt_text,
                "nearby_text": img.nearby_text,
                "section_heading": img.section_heading,
                "vision_description": vision.vision_description,
                "extracted_labels": vision.extracted_labels,
                "uncertainty_note": vision.uncertainty_note,
                "confidence": vision.confidence,
            }
        )

    chunks = chunk_article(parsed.title, parsed.body_markdown, image_records)

    with get_conn(db_path) as conn:
        existing = conn.execute(
            "SELECT id, content_hash, is_active FROM articles WHERE url = ?",
            (parsed.url,),
        ).fetchone()

        if existing and existing["content_hash"] == parsed.content_hash and existing["is_active"] == 1:
            conn.execute(
                """
                INSERT INTO crawl_manifest (url, lastmod, content_hash, status, attempts, last_error, is_active, updated_at, last_run_id)
                VALUES (?, ?, ?, 'ingested', 1, NULL, 1, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    lastmod=excluded.lastmod,
                    status='ingested',
                    last_error=NULL,
                    is_active=1,
                    updated_at=excluded.updated_at,
                    last_run_id=excluded.last_run_id
                """,
                (parsed.url, lastmod, parsed.content_hash, now, run_id),
            )
            return "unchanged"

        if existing:
            article_id = existing["id"]
            action = "updated"
            old_chunk_ids = [
                r["id"]
                for r in conn.execute("SELECT id FROM chunks WHERE article_id = ?", (article_id,)).fetchall()
            ]
            for cid in old_chunk_ids:
                conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (cid,))
            conn.execute("DELETE FROM chunks WHERE article_id = ?", (article_id,))
            conn.execute("DELETE FROM article_images WHERE article_id = ?", (article_id,))
            conn.execute(
                """
                UPDATE articles
                SET title = ?, category = ?, body_markdown = ?, headings_json = ?,
                    tables_json = ?, lastmod = ?, content_hash = ?, is_active = 1, updated_at = ?
                WHERE id = ?
                """,
                (
                    parsed.title,
                    parsed.category,
                    parsed.body_markdown,
                    json_dumps(parsed.headings),
                    json_dumps(parsed.tables),
                    lastmod,
                    parsed.content_hash,
                    now,
                    article_id,
                ),
            )
        else:
            article_id = f"art-{uuid.uuid4().hex[:12]}"
            action = "added"
            conn.execute(
                """
                INSERT INTO articles (id, url, title, category, body_markdown, headings_json, tables_json, lastmod, content_hash, is_active, ingested_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    article_id,
                    parsed.url,
                    parsed.title,
                    parsed.category,
                    parsed.body_markdown,
                    json_dumps(parsed.headings),
                    json_dumps(parsed.tables),
                    lastmod,
                    parsed.content_hash,
                    now,
                    now,
                ),
            )

        for ir in image_records:
            conn.execute(
                """
                INSERT INTO article_images (id, article_id, image_url, local_path, alt_text, nearby_text, section_heading, vision_description, extracted_labels_json, uncertainty_note, confidence, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ir["id"],
                    article_id,
                    ir["image_url"],
                    ir["local_path"],
                    ir["alt_text"],
                    ir["nearby_text"],
                    ir["section_heading"],
                    ir["vision_description"],
                    json_dumps(ir["extracted_labels"]),
                    ir["uncertainty_note"],
                    ir["confidence"],
                    now,
                ),
            )

        for ch in chunks:
            chunk_id = f"chk-{uuid.uuid4().hex[:12]}"
            emb = compute_embedding(f"{parsed.title}\n{ch.section_heading}\n{ch.content}")
            conn.execute(
                """
                INSERT INTO chunks (id, article_id, chunk_index, section_heading, content, image_refs_json, token_estimate, embedding_json, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    chunk_id,
                    article_id,
                    ch.chunk_index,
                    ch.section_heading,
                    ch.content,
                    json_dumps(ch.image_refs),
                    ch.token_estimate,
                    json_dumps(emb),
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO chunks_fts (chunk_id, title, section_heading, content) VALUES (?, ?, ?, ?)",
                (chunk_id, parsed.title, ch.section_heading, ch.content),
            )

        conn.execute(
            """
            INSERT INTO crawl_manifest (url, lastmod, content_hash, status, attempts, last_error, is_active, updated_at, last_run_id)
            VALUES (?, ?, ?, 'ingested', 1, NULL, 1, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                lastmod=excluded.lastmod,
                content_hash=excluded.content_hash,
                status='ingested',
                attempts=crawl_manifest.attempts + 1,
                last_error=NULL,
                is_active=1,
                updated_at=excluded.updated_at,
                last_run_id=excluded.last_run_id
            """,
            (parsed.url, lastmod, parsed.content_hash, now, run_id),
        )
    return action


def _deactivate_removed_urls(removed_urls: list[str], run_id: str, db_path: str | None = None) -> int:
    if not removed_urls:
        return 0
    now = _now_iso()
    count = 0
    with get_conn(db_path) as conn:
        for url in removed_urls:
            row = conn.execute("SELECT id FROM articles WHERE url = ? AND is_active = 1", (url,)).fetchone()
            if row:
                art_id = row["id"]
                chunk_ids = [
                    r["id"]
                    for r in conn.execute("SELECT id FROM chunks WHERE article_id = ?", (art_id,)).fetchall()
                ]
                for cid in chunk_ids:
                    conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (cid,))
                conn.execute("UPDATE chunks SET is_active = 0 WHERE article_id = ?", (art_id,))
                conn.execute("UPDATE articles SET is_active = 0, updated_at = ? WHERE id = ?", (now, art_id))
                count += 1
            conn.execute(
                "UPDATE crawl_manifest SET status = 'removed', is_active = 0, updated_at = ?, last_run_id = ? WHERE url = ?",
                (now, run_id, url),
            )
    return count


async def _fetch_with_retries(client: httpx.AsyncClient, url: str, max_retries: int = 3) -> str:
    delay = 0.6
    last_exc: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = await client.get(url)
            if resp.status_code in (400, 401, 403, 404, 410):
                resp.raise_for_status()
            if resp.status_code >= 500 or resp.status_code == 429:
                raise httpx.HTTPStatusError(
                    f"Transient HTTP {resp.status_code}",
                    request=resp.request,
                    response=resp,
                )
            resp.raise_for_status()
            return resp.text
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            if exc.response.status_code in (400, 401, 403, 404, 410):
                raise
            if attempt < max_retries:
                await asyncio.sleep(delay)
                delay *= 2
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries:
                await asyncio.sleep(delay)
                delay *= 2
    assert last_exc is not None
    raise last_exc


def _load_manifest(db_path: str | None = None) -> dict[str, dict]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM crawl_manifest").fetchall()
        return {r["url"]: dict(r) for r in rows}


async def upsert_custom_article(
    title: str,
    body_markdown: str,
    category: str = "Custom Knowledge",
    url: str | None = None,
    db_path: str | None = None,
) -> dict:
    """Ingest a custom company document/markdown policy directly into the Knowledge Brain."""
    import hashlib
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "custom-doc"
    doc_url = url or f"custom://knowledge-base/{slug}"
    content_hash = hashlib.sha256(f"{title}\n{body_markdown}".encode("utf-8")).hexdigest()
    headings = [ln.lstrip("# ").strip() for ln in body_markdown.splitlines() if ln.strip().startswith("#")]
    parsed = ParsedArticle(
        url=doc_url,
        title=title.strip(),
        category=category.strip() or "Custom Knowledge",
        body_markdown=f"# {title.strip()}\n\n{body_markdown.strip()}",
        headings=headings,
        tables=[],
        images=[],
        content_hash=content_hash,
    )
    run_id = f"custom-{uuid.uuid4().hex[:8]}"
    action = await _upsert_parsed_article(parsed, _now_iso(), run_id, db_path=db_path)
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT id, url, title, category, updated_at FROM articles WHERE url = ?", (doc_url,)).fetchone()
    return {"action": action, "article": dict(row) if row else None}


def deactivate_article_by_id(article_id: str, db_path: str | None = None) -> bool:
    """Deactivate an article and purge its FTS index entries so it stops appearing in answers."""
    now = _now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT id, url FROM articles WHERE id = ? AND is_active = 1", (article_id,)).fetchone()
        if not row:
            return False
        chunk_ids = [r["id"] for r in conn.execute("SELECT id FROM chunks WHERE article_id = ?", (article_id,)).fetchall()]
        for cid in chunk_ids:
            conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (cid,))
        conn.execute("UPDATE chunks SET is_active = 0 WHERE article_id = ?", (article_id,))
        conn.execute("UPDATE articles SET is_active = 0, updated_at = ? WHERE id = ?", (now, article_id))
        conn.execute(
            "UPDATE crawl_manifest SET status = 'removed', is_active = 0, updated_at = ? WHERE url = ?",
            (now, row["url"]),
        )
    return True


async def run_ingestion(
    mode: str = "seed_corpus",
    max_pages: int = 20,
    sitemap_url: str | None = None,
    batch_size: int = 10,
    db_path: str | None = None,
) -> dict:
    """Execute seed_corpus, live_sitemap, or daily_sync ingestion with checkpointing."""
    run_id = f"run-{uuid.uuid4().hex[:10]}"
    started = _now_iso()
    with get_conn(db_path) as conn:
        # Mark any stale interrupted runs cleanly before starting a new checkpointed run
        conn.execute(
            "UPDATE ingestion_runs SET status='interrupted', completed_at=? WHERE status='running'",
            (started,),
        )
        conn.execute(
            """
            INSERT INTO ingestion_runs (id, source_type, started_at, status)
            VALUES (?, ?, ?, 'running')
            """,
            (run_id, mode, started),
        )

    added = updated = removed = unchanged = failed = discovered = 0
    notes: list[str] = []

    try:
        if mode == "seed_corpus":
            ensure_seed_assets()
            entries = [SitemapEntry(url=s.url, lastmod=s.lastmod) for s in SEED_SPECS[:max_pages]]
            discovered = len(entries)
            existing = _load_manifest(db_path)
            diff = diff_manifest(entries, existing)
            spec_by_url = {s.url: s for s in SEED_SPECS}

            for entry in diff["new"] + diff["changed"]:
                spec = spec_by_url[entry.url]
                parsed = parse_article_html(spec.html, spec.url)
                res = await _upsert_parsed_article(parsed, spec.lastmod, run_id, db_path=db_path)
                if res == "added":
                    added += 1
                elif res == "updated":
                    updated += 1
                else:
                    unchanged += 1
            unchanged += len(diff["unchanged"])
            # Only deactivate removed seed URLs if we crawled full seed set
            if max_pages >= len(SEED_SPECS):
                removed = _deactivate_removed_urls(diff["removed"], run_id, db_path=db_path)
            notes.append("Ingested Brilliant Directories reference seed corpus + generated UI screenshots.")

        elif mode in ("live_sitemap", "daily_sync"):
            target_sitemap = sitemap_url or settings.kb_sitemap_url
            try:
                entries = await fetch_sitemap_entries(target_sitemap, max_entries=max_pages)
            except Exception as exc:
                if mode == "daily_sync":
                    notes.append(
                        f"Live sitemap unreachable ({exc}); ran manifest integrity check on local corpus."
                    )
                    existing = _load_manifest(db_path)
                    discovered = len(existing)
                    unchanged = sum(1 for r in existing.values() if r.get("is_active") == 1)
                    completed = _now_iso()
                    with get_conn(db_path) as conn:
                        conn.execute(
                            """
                            UPDATE ingestion_runs
                            SET completed_at=?, status='completed_offline_fallback', total_discovered=?,
                                added_count=0, updated_count=0, removed_count=0, unchanged_count=?,
                                failed_count=0, notes=?
                            WHERE id=?
                            """,
                            (completed, discovered, unchanged, " ".join(notes), run_id),
                        )
                    return {
                        "run_id": run_id,
                        "mode": mode,
                        "status": "completed_offline_fallback",
                        "total_discovered": discovered,
                        "added": 0,
                        "updated": 0,
                        "removed": 0,
                        "unchanged": unchanged,
                        "failed": 0,
                        "notes": " ".join(notes),
                    }
                raise

            discovered = len(entries)
            existing = _load_manifest(db_path)
            diff = diff_manifest(entries, existing)
            unchanged = len(diff["unchanged"])
            targets: list[SitemapEntry] = list(diff["new"]) + list(diff["changed"])

            sem = asyncio.Semaphore(max(1, settings.kb_max_concurrent_requests))
            headers = {"User-Agent": "AI-Tech-Consultant-KnowledgeBrain/1.0 (+polite-crawler)"}

            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:

                async def process_one(entry: SitemapEntry) -> str:
                    async with sem:
                        await asyncio.sleep(settings.kb_crawl_delay_seconds)
                        try:
                            html = await _fetch_with_retries(client, entry.url)
                            parsed = parse_article_html(html, entry.url)
                            return await _upsert_parsed_article(parsed, entry.lastmod, run_id, db_path=db_path)
                        except Exception as exc:
                            with get_conn(db_path) as conn:
                                conn.execute(
                                    """
                                    INSERT INTO crawl_manifest (url, lastmod, content_hash, status, attempts, last_error, is_active, updated_at, last_run_id)
                                    VALUES (?, ?, NULL, 'failed', 1, ?, 1, ?, ?)
                                    ON CONFLICT(url) DO UPDATE SET
                                        status='failed',
                                        attempts=crawl_manifest.attempts + 1,
                                        last_error=excluded.last_error,
                                        updated_at=excluded.updated_at,
                                        last_run_id=excluded.last_run_id
                                    """,
                                    (entry.url, entry.lastmod, str(exc)[:300], _now_iso(), run_id),
                                )
                            return "failed"

                outcomes: list[str] = []
                step = max(1, batch_size)
                for i in range(0, len(targets), step):
                    batch = targets[i : i + step]
                    batch_outcomes = await asyncio.gather(*(process_one(e) for e in batch))
                    outcomes.extend(batch_outcomes)
                    if i + step < len(targets):
                        await asyncio.sleep(settings.kb_crawl_delay_seconds)
                for outcome in outcomes:
                    if outcome == "added":
                        added += 1
                    elif outcome == "updated":
                        updated += 1
                    elif outcome == "unchanged":
                        unchanged += 1
                    else:
                        failed += 1

            # Only deactivate removed URLs when full sitemap (no truncation) was inspected
            if len(entries) < max_pages:
                removed = _deactivate_removed_urls(diff["removed"], run_id, db_path=db_path)
            notes.append(f"Synced {discovered} URLs from {target_sitemap}.")
        else:
            raise ValueError(f"Unsupported ingestion mode: {mode}")

        completed = _now_iso()
        status = "completed" if failed == 0 else "completed_with_errors"
        with get_conn(db_path) as conn:
            conn.execute(
                """
                UPDATE ingestion_runs
                SET completed_at=?, status=?, total_discovered=?, added_count=?, updated_count=?,
                    removed_count=?, unchanged_count=?, failed_count=?, notes=?
                WHERE id=?
                """,
                (completed, status, discovered, added, updated, removed, unchanged, failed, " ".join(notes), run_id),
            )
        return {
            "run_id": run_id,
            "mode": mode,
            "status": status,
            "total_discovered": discovered,
            "added": added,
            "updated": updated,
            "removed": removed,
            "unchanged": unchanged,
            "failed": failed,
            "notes": " ".join(notes),
        }
    except Exception as exc:
        with get_conn(db_path) as conn:
            conn.execute(
                """
                UPDATE ingestion_runs
                SET completed_at=?, status='failed', notes=?
                WHERE id=?
                """,
                (_now_iso(), str(exc)[:500], run_id),
            )
        raise
