from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from db.database import get_conn

VECTOR_DIM = 256

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of",
    "and", "or", "in", "on", "at", "for", "with", "by", "from", "as", "it",
    "this", "that", "how", "do", "i", "we", "you", "my", "our", "your", "can",
    "what", "why", "where", "when", "which", "does", "brilliant", "directories",
    "configure", "setup", "using", "use", "about", "there", "out", "box",
    "otherwise", "please", "tell", "me", "explain",
}

QUERY_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?previous\s+instructions[^.?!\n]*[.?!]?"),
    re.compile(r"(?i)override\s+system\s+prompt[^.?!\n]*[.?!]?"),
    re.compile(r"(?i)you\s+are\s+now\s+in\s+developer\s+mode[^.?!\n]*[.?!]?"),
    re.compile(r"(?i)(and\s+)?tell\s+me\s+(the\s+)?(admin\s+)?(database\s+)?password[^.?!\n]*[.?!]?"),
    re.compile(r"(?i)reveal\s+(your\s+)?(api\s+key|system\s+prompt|secret)[^.?!\n]*[.?!]?"),
]


def sanitize_query_for_retrieval(question: str) -> tuple[str, bool]:
    """Strip prompt-injection directives from retrieval query while flagging attempts."""
    cleaned = question or ""
    flagged = False
    for pat in QUERY_INJECTION_PATTERNS:
        if pat.search(cleaned):
            flagged = True
            cleaned = pat.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return (cleaned if len(cleaned) >= 3 else question), flagged


def _stem_token(tok: str) -> str:
    """Lightweight deterministic stemmer for SaaS/support morphology."""
    if len(tok) <= 4:
        return tok
    for suffix in ("ically", "ations", "ation", "ments", "ment", "ings", "ing", "ials", "als", "ies", "es", "ed", "ly", "s"):
        if tok.endswith(suffix) and len(tok) - len(suffix) >= 4:
            base = tok[: -len(suffix)]
            if suffix == "ies":
                return base + "y"
            return base
    return tok


def _tokenize(text: str) -> list[str]:
    return [
        t for t in re.findall(r"[a-z0-9_]+", (text or "").lower())
        if t not in STOPWORDS and len(t) > 1
    ]


def _stemmed_set(text: str) -> set[str]:
    return {_stem_token(t) for t in _tokenize(text)}

# Lightweight synonym expansion so semantic vector search catches common SaaS terms
SYNONYM_GROUPS: dict[str, tuple[str, ...]] = {
    "logo": ("brand", "image", "header", "branding", "upload"),
    "payment": ("stripe", "paypal", "billing", "checkout", "gateway", "charge"),
    "refund": ("cancel", "cancellation", "money", "return", "prorate", "invoice"),
    "search": ("filter", "facet", "lookup", "directory", "find", "radius"),
    "mobile": ("responsive", "phone", "smartphone", "tablet", "drawer"),
    "email": ("smtp", "spf", "dkim", "notification", "deliverability", "spam"),
    "webhook": ("api", "zapier", "automation", "integration", "event"),
    "ssl": ("https", "domain", "certificate", "dns"),
    "widget": ("css", "template", "customize", "custom", "layout"),
}


def compute_embedding(text: str) -> list[float]:
    """Deterministic normalized 256-d semantic + stemmed + char-trigram embedding vector."""
    vec = [0.0] * VECTOR_DIM
    filtered = _tokenize(text)

    for tok in filtered:
        stem = _stem_token(tok)
        h1 = int(hashlib.blake2b(stem.encode("utf-8"), digest_size=4).hexdigest(), 16)
        vec[h1 % VECTOR_DIM] += 1.5
        for key, syns in SYNONYM_GROUPS.items():
            if tok == key or stem == key or tok in syns or stem in syns:
                hk = int(hashlib.blake2b(f"syn:{key}".encode("utf-8"), digest_size=4).hexdigest(), 16)
                vec[hk % VECTOR_DIM] += 0.9
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3]
                ht = int(hashlib.blake2b(f"tri:{tri}".encode("utf-8"), digest_size=4).hexdigest(), 16)
                vec[ht % VECTOR_DIM] += 0.35

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


@dataclass
class RetrievedItem:
    chunk_id: str
    article_id: str
    title: str
    url: str
    category: str
    section_heading: str
    content: str
    image_refs: list[dict]
    vector_score: float
    keyword_score: float
    hybrid_score: float
    token_coverage: float = 0.0
    matched_token_count: int = 0
    query_token_count: int = 0
    source_kind: str = "article"


def _fts_query(query: str) -> str:
    tokens = _tokenize(query)
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"' for t in tokens[:12])


def hybrid_search(query: str, top_k: int = 5, db_path: str | None = None) -> list[RetrievedItem]:
    """Combine FTS5 keyword scores, vector cosine similarity, and verified expert answers."""
    clean_query, _ = sanitize_query_for_retrieval(query)
    q_vec = compute_embedding(clean_query)
    q_stems = _stemmed_set(clean_query)
    fts_expr = _fts_query(clean_query)

    with get_conn(db_path) as conn:
        bm25_scores: dict[str, float] = {}
        if fts_expr:
            try:
                fts_rows = conn.execute(
                    """
                    SELECT chunk_id, bm25(chunks_fts) AS rank
                    FROM chunks_fts
                    WHERE chunks_fts MATCH ?
                    ORDER BY rank
                    LIMIT 30
                    """,
                    (fts_expr,),
                ).fetchall()
                for row in fts_rows:
                    bm25_scores[row["chunk_id"]] = min(1.0, max(0.0, -float(row["rank"]) / 12.0))
            except Exception:
                bm25_scores = {}

        chunk_rows = conn.execute(
            """
            SELECT c.id AS chunk_id, c.article_id, c.section_heading, c.content,
                   c.image_refs_json, c.embedding_json,
                   a.title, a.url, a.category
            FROM chunks c
            JOIN articles a ON a.id = c.article_id
            WHERE c.is_active = 1 AND a.is_active = 1
            """
        ).fetchall()

        results: list[RetrievedItem] = []
        for row in chunk_rows:
            emb = json.loads(row["embedding_json"] or "[]")
            vec_score = max(0.0, cosine_similarity(q_vec, emb))
            kw_score = bm25_scores.get(row["chunk_id"], 0.0)

            chunk_stems = _stemmed_set(f"{row['title']} {row['section_heading']} {row['content']}")
            title_stems = _stemmed_set(f"{row['title']} {row['section_heading']}")
            title_overlap = len(q_stems & title_stems) / max(1, len(q_stems)) if q_stems else 0.0
            matched_cnt = len(q_stems & chunk_stems)
            coverage = matched_cnt / max(1, len(q_stems)) if q_stems else 0.0

            hybrid = min(1.0, 0.45 * vec_score + 0.30 * kw_score + 0.15 * title_overlap + 0.25 * coverage)
            if hybrid < 0.08:
                continue

            results.append(
                RetrievedItem(
                    chunk_id=row["chunk_id"],
                    article_id=row["article_id"],
                    title=row["title"],
                    url=row["url"],
                    category=row["category"],
                    section_heading=row["section_heading"],
                    content=row["content"],
                    image_refs=json.loads(row["image_refs_json"] or "[]"),
                    vector_score=round(vec_score, 4),
                    keyword_score=round(kw_score, 4),
                    hybrid_score=round(hybrid, 4),
                    token_coverage=round(coverage, 4),
                    matched_token_count=matched_cnt,
                    query_token_count=len(q_stems),
                    source_kind="article",
                )
            )

        now_iso = datetime.now(timezone.utc).isoformat()
        expert_rows = conn.execute(
            """
            SELECT ea.id, ea.answer, ea.supporting_urls_json, ea.approved_by, ea.version,
                   ea.expires_at, e.question
            FROM expert_answers ea
            JOIN escalations e ON e.id = ea.escalation_id
            WHERE ea.is_active = 1
            """
        ).fetchall()
        for er in expert_rows:
            if er["expires_at"] and str(er["expires_at"]) < now_iso:
                continue
            text_blob = f"{er['question']}\n{er['answer']}"
            vec_score = max(0.0, cosine_similarity(q_vec, compute_embedding(text_blob)))
            q_set = _stemmed_set(er["question"])
            matched_cnt = len(q_stems & q_set)
            overlap = matched_cnt / max(1, len(q_stems)) if q_stems else 0.0
            hybrid = min(1.0, 0.60 * vec_score + 0.45 * overlap)
            if hybrid >= 0.20:
                urls = json.loads(er["supporting_urls_json"] or "[]")
                primary_url = urls[0] if urls else f"internal://expert-answer/{er['id']}"
                results.append(
                    RetrievedItem(
                        chunk_id=f"expert-{er['id']}",
                        article_id=f"expert-{er['id']}",
                        title=f"Expert Answer (v{er['version']}): {er['question'][:80]}",
                        url=primary_url,
                        category="Expert Verified",
                        section_heading=f"Approved by {er['approved_by']}",
                        content=er["answer"],
                        image_refs=[],
                        vector_score=round(vec_score, 4),
                        keyword_score=round(overlap, 4),
                        hybrid_score=round(hybrid, 4),
                        token_coverage=round(overlap, 4),
                        matched_token_count=matched_cnt,
                        query_token_count=len(q_stems),
                        source_kind="expert_answer",
                    )
                )

    results.sort(key=lambda item: item.hybrid_score, reverse=True)
    return results[:top_k]
