"""Knowledge Brain: source-grounded ingestion, deduplication, and hybrid retrieval."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Any

from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.core.epistemic import Citation
from brahmastra.models.entities import KnowledgeSource
from brahmastra.services.seo_auditor import fetch_url

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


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
    """Store a text/transcript/document source deduplicated per workspace by content SHA-256."""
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
    """Retrieve highest-relevance cited snippets scoped strictly to a workspace."""
    sources = (
        await db.execute(
            select(KnowledgeSource).where(KnowledgeSource.workspace_id == workspace_id)
        )
    ).scalars().all()

    if not sources:
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
        # Return most recent sources when query has no searchable tokens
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

    # Build chunk corpus for BM25-like scoring
    chunk_records: list[tuple[KnowledgeSource, str, Counter[str], int]] = []
    df: Counter[str] = Counter()
    for src in sources:
        title_prefix = f"{src.title}. "
        for chunk in _chunk_text(src.content):
            tokens = _tokenize(title_prefix + chunk)
            tf = Counter(tokens)
            for term in set(tf):
                df[term] += 1
            chunk_records.append((src, chunk, tf, len(tokens)))

    if not chunk_records:
        return []

    n_docs = len(chunk_records)
    avg_dl = sum(r[3] for r in chunk_records) / max(1, n_docs)
    k1 = 1.4
    b = 0.75

    scored: list[tuple[float, KnowledgeSource, str]] = []
    query_lower = query.lower().strip()
    for src, chunk, tf, dl in chunk_records:
        score = 0.0
        for term in query_tokens:
            if term not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            freq = tf[term]
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * ((freq * (k1 + 1.0)) / max(1e-6, denom))

        # Exact phrase bonus
        if query_lower in (src.title + " " + chunk).lower():
            score += 2.0

        if score > 0:
            scored.append((score, src, chunk))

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
