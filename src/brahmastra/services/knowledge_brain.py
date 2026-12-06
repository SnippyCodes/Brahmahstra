"""Knowledge Brain: S3/local file storage, chunking, pgvector embeddings & hybrid retrieval."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Any

from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.core.aws import s3_artifact_store
from brahmastra.core.epistemic import Citation
from brahmastra.models.entities import FileObject, KnowledgeChunk, KnowledgeSource, Workspace
from brahmastra.services.seo_auditor import fetch_url

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_EMBED_DIM = 64


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def compute_text_embedding(text: str, dim: int = _EMBED_DIM) -> list[float]:
    """Compute a deterministic L2-normalized dense vector over unigrams and bigrams."""
    tokens = _tokenize(text)
    if not tokens:
        return [0.0] * dim

    vec = [0.0] * dim
    features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-9:
        return [0.0] * dim
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two dense embedding vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return max(0.0, min(1.0, dot))


def _chunk_text(text: str, chunk_size: int = 700, overlap: int = 120) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        chunks.append(cleaned[start:end].strip())
        if end >= len(cleaned):
            break
        start = max(start + 1, end - overlap)
    return chunks


def extract_clean_text_from_html(html: str) -> tuple[str, str]:
    """Return (page_title, clean_body_text) stripped of boilerplate scripts and styles."""
    soup = BeautifulSoup(html or "", "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    body = soup.get_text(" ", strip=True)
    body = re.sub(r"\s+", " ", body).strip()
    return title, body


async def store_workspace_file(
    db: AsyncSession,
    *,
    workspace_id: str,
    organization_id: str | None,
    uploaded_by: str | None,
    filename: str,
    content_type: str,
    data: bytes,
) -> FileObject:
    """Persist file bytes in S3/local storage and save FileObject metadata in SQL."""
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", filename.strip())[:160] or "upload.bin"
    object_path = f"orgs/{organization_id or 'default'}/workspaces/{workspace_id}/files/{hashlib.sha256(data).hexdigest()[:12]}_{safe_name}"
    stored = await s3_artifact_store.put_bytes(
        object_path=object_path,
        data=data,
        content_type=content_type,
    )
    record = FileObject(
        organization_id=organization_id,
        workspace_id=workspace_id,
        uploaded_by=uploaded_by,
        filename=safe_name,
        content_type=content_type,
        size_bytes=len(data),
        storage_backend=stored["backend"],
        object_path=stored["object_path"],
        object_uri=stored["uri"],
    )
    db.add(record)
    await db.flush()
    return record


async def _persist_chunks_for_source(
    db: AsyncSession,
    *,
    source: KnowledgeSource,
    organization_id: str | None,
) -> None:
    chunks = _chunk_text(source.content)
    for idx, chunk_text in enumerate(chunks):
        vec = compute_text_embedding(f"{source.title}. {chunk_text}")
        db.add(
            KnowledgeChunk(
                organization_id=organization_id,
                workspace_id=source.workspace_id,
                source_id=source.id,
                chunk_index=idx,
                content=chunk_text,
                metadata_json={
                    "title": source.title,
                    "url": source.url,
                    "source_type": source.source_type,
                    "fetched_at": source.fetched_at.isoformat() if source.fetched_at else None,
                },
                embedding_json=vec,
                embedding_vec=vec,
            )
        )


async def ingest_text_source(
    db: AsyncSession,
    *,
    workspace_id: str,
    title: str,
    content: str,
    source_type: str = "note",
    url: str | None = None,
    consent_scope: str = "workspace_only",
    metadata: dict[str, Any] | None = None,
) -> tuple[KnowledgeSource, bool]:
    """Store a source deduplicated per workspace, archive to GCS/local, and index chunks."""
    cleaned = content.strip()
    if not cleaned:
        raise ValueError("Knowledge source content cannot be empty")

    content_hash = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
    existing_q = select(KnowledgeSource).where(
        KnowledgeSource.workspace_id == workspace_id,
        KnowledgeSource.content_hash == content_hash,
    )
    existing = (await db.execute(existing_q)).scalar_one_or_none()
    if existing is not None:
        return existing, False

    ws = (await db.execute(select(Workspace).where(Workspace.id == workspace_id))).scalar_one_or_none()
    org_id = ws.organization_id if ws else None

    src = KnowledgeSource(
        workspace_id=workspace_id,
        source_type=source_type,
        title=title.strip()[:300] or "Untitled Source",
        url=url,
        content=cleaned,
        content_hash=content_hash,
        consent_scope=consent_scope,
        metadata_json=metadata or {},
    )
    db.add(src)
    await db.flush()
    await _persist_chunks_for_source(db, source=src, organization_id=org_id)
    await db.flush()
    return src, True


async def ingest_url_source(
    db: AsyncSession,
    *,
    workspace_id: str,
    url: str,
    source_type: str = "webpage",
    consent_scope: str = "workspace_only",
    allow_local: bool | None = None,
) -> tuple[KnowledgeSource, bool]:
    """Fetch a public URL cleanly and ingest its extracted text into the Knowledge Brain."""
    page = await fetch_url(url, allow_local=allow_local)
    if page.error or page.status_code == 0 or page.status_code >= 400:
        raise ValueError(
            f"Unable to ingest '{url}': HTTP {page.status_code} ({page.error or 'fetch failed'})"
        )

    title, body = extract_clean_text_from_html(page.html)
    if not body:
        raise ValueError(f"No extractable text content found at '{page.url}'")

    return await ingest_text_source(
        db,
        workspace_id=workspace_id,
        title=title or page.url,
        content=body[:40000],
        source_type=source_type,
        url=page.url,
        consent_scope=consent_scope,
        metadata={"http_status": page.status_code, "ttfb_ms": page.ttfb_ms},
    )


async def search_knowledge_sources(
    db: AsyncSession,
    *,
    workspace_id: str,
    query: str,
    limit: int = 5,
) -> list[Citation]:
    """Retrieve highest-relevance cited snippets via hybrid BM25 + vector cosine similarity."""
    sources = (
        await db.execute(
            select(KnowledgeSource).where(KnowledgeSource.workspace_id == workspace_id)
        )
    ).scalars().all()
    if not sources:
        return []

    source_by_id = {s.id: s for s in sources}
    query_tokens = _tokenize(query)
    if not query_tokens:
        recent = sorted(sources, key=lambda s: s.fetched_at, reverse=True)[:limit]
        return [
            Citation(
                source_id=s.id,
                title=s.title,
                url=s.url,
                fetched_at=s.fetched_at.isoformat(),
                excerpt=s.content[:320],
                confidence=0.65,
            )
            for s in recent
        ]

    query_vec = compute_text_embedding(query)
    bind = db.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "sqlite"

    # On PostgreSQL, push top-K vector nearest-neighbor filtering to pgvector instead of scanning all rows.
    chunk_stmt = select(KnowledgeChunk).where(KnowledgeChunk.workspace_id == workspace_id)
    if dialect_name == "postgresql":
        from pgvector.sqlalchemy import Vector
        from sqlalchemy import cast

        candidate_limit = max(limit * 8, 40)
        chunk_stmt = (
            chunk_stmt.where(KnowledgeChunk.embedding_vec.is_not(None))
            .order_by(cast(KnowledgeChunk.embedding_vec, Vector(64)).cosine_distance(query_vec))
            .limit(candidate_limit)
        )
    db_chunks = (await db.execute(chunk_stmt)).scalars().all()

    chunk_records: list[tuple[KnowledgeSource, str, Counter[str], int, list[float]]] = []
    df: Counter[str] = Counter()

    if db_chunks:
        for ch in db_chunks:
            src = source_by_id.get(ch.source_id)
            if src is None:
                continue
            tokens = _tokenize(f"{src.title}. {ch.content}")
            tf = Counter(tokens)
            for term in set(tf):
                df[term] += 1
            vec = ch.embedding_json or compute_text_embedding(f"{src.title}. {ch.content}")
            chunk_records.append((src, ch.content, tf, len(tokens), vec))
    else:
        for src in sources:
            for chunk in _chunk_text(src.content):
                tokens = _tokenize(f"{src.title}. {chunk}")
                tf = Counter(tokens)
                for term in set(tf):
                    df[term] += 1
                vec = compute_text_embedding(f"{src.title}. {chunk}")
                chunk_records.append((src, chunk, tf, len(tokens), vec))

    if not chunk_records:
        return []

    n_docs = len(chunk_records)
    avg_dl = sum(r[3] for r in chunk_records) / max(1, n_docs)
    k1 = 1.4
    b = 0.75

    scored: list[tuple[float, KnowledgeSource, str]] = []
    query_lower = query.lower().strip()
    for src, chunk, tf, dl, vec in chunk_records:
        bm25 = 0.0
        for term in query_tokens:
            if term not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            freq = tf[term]
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            bm25 += idf * ((freq * (k1 + 1.0)) / max(1e-6, denom))

        vec_sim = cosine_similarity(query_vec, vec)
        phrase_bonus = 2.0 if query_lower in (src.title + " " + chunk).lower() else 0.0
        total_score = bm25 + (2.5 * vec_sim) + phrase_bonus
        if bm25 > 0 or vec_sim >= 0.25 or phrase_bonus > 0:
            scored.append((total_score, src, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    max_score = scored[0][0] if scored else 1.0

    results: list[Citation] = []
    seen_sources: set[str] = set()
    for raw_score, src, chunk in scored:
        if src.id in seen_sources and len(scored) > limit:
            continue
        seen_sources.add(src.id)
        norm_conf = round(min(0.98, max(0.4, 0.5 + 0.45 * (raw_score / max(1e-6, max_score)))), 2)
        results.append(
            Citation(
                source_id=src.id,
                title=src.title,
                url=src.url,
                fetched_at=src.fetched_at.isoformat(),
                excerpt=chunk[:420],
                confidence=norm_conf,
            )
        )
        if len(results) >= limit:
            break

    return results
