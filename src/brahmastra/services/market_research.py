"""Live Market Research Agent: web-source gathering with references, dates & confidence levels."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.core.epistemic import EvidenceLabel
from brahmastra.core.llm import ModelTier, model_router
from brahmastra.models.entities import BrandDocument, MarketResearchReport, Workspace
from brahmastra.services.knowledge_brain import (
    extract_clean_text_from_html,
    ingest_text_source,
    search_knowledge_sources,
)
from brahmastra.services.onboarding import upsert_brand_document
from brahmastra.services.seo_auditor import fetch_url
from brahmastra.services.video_research import youtube_client


def _confidence_bucket(score: float) -> str:
    if score >= 0.78:
        return "high"
    if score >= 0.55:
        return "medium"
    return "low"


async def run_live_market_research(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str | None,
    topic: str,
    competitor_urls: list[str] | None = None,
    focus_areas: list[str] | None = None,
    update_competitor_doc: bool = True,
    allow_local: bool | None = None,
) -> MarketResearchReport:
    """Gather live competitor/web sources + Knowledge Brain signals into a cited research report."""
    start = time.perf_counter()
    clean_topic = topic.strip()
    areas = focus_areas or ["industry", "competitors", "target_audience", "market_trends", "opportunities"]
    urls_to_fetch = [u.strip() for u in (competitor_urls or []) if u.strip()][:5]

    references: list[dict[str, Any]] = []
    ingested_urls: list[str] = []
    fetch_errors: list[str] = []
    now_iso = datetime.now(UTC).isoformat()

    async def _fetch_one(target_url: str) -> tuple[str, Any]:
        try:
            page = await fetch_url(target_url, allow_local=allow_local)
            return target_url, page
        except ValueError as exc:
            return target_url, exc

    fetched_pages = await asyncio.gather(*(_fetch_one(u) for u in urls_to_fetch))
    for url, page_or_err in fetched_pages:
        if isinstance(page_or_err, ValueError):
            fetch_errors.append(f"{url}: {page_or_err}")
            continue
        if page_or_err.error or page_or_err.status_code == 0 or page_or_err.status_code >= 400:
            fetch_errors.append(
                f"{url}: Unable to ingest '{url}': HTTP {page_or_err.status_code} ({page_or_err.error or 'fetch failed'})"
            )
            continue
        page_title, body = extract_clean_text_from_html(page_or_err.html)
        if not body:
            fetch_errors.append(f"{url}: No extractable text content found at '{page_or_err.url}'")
            continue
        src, _ = await ingest_text_source(
            db,
            workspace_id=workspace.id,
            title=page_title or page_or_err.url,
            content=body[:40000],
            source_type="competitor_page",
            url=page_or_err.url,
            metadata={"http_status": page_or_err.status_code, "ttfb_ms": page_or_err.ttfb_ms},
        )
        ingested_urls.append(src.url or url)
        references.append(
            {
                "title": src.title,
                "url": src.url or url,
                "source_date": src.fetched_at.isoformat(),
                "source_type": "live_competitor_crawl",
                "excerpt": src.content[:280],
                "confidence_score": 0.9,
            }
        )

    # Query workspace Knowledge Brain (now enriched with any newly crawled competitor pages)
    citations = await search_knowledge_sources(
        db, workspace_id=workspace.id, query=clean_topic, limit=6
    )
    seen_ref_urls = {r.get("url") for r in references if r.get("url")}
    for c in citations:
        if c.url and c.url in seen_ref_urls:
            continue
        references.append(
            {
                "title": c.title,
                "url": c.url,
                "source_date": c.fetched_at,
                "source_type": "knowledge_brain",
                "excerpt": c.excerpt[:280],
                "confidence_score": c.confidence,
            }
        )

    # Optional YouTube market-trend pulse (quota-guarded)
    yt_res = await youtube_client.search_videos_with_quota_guard(
        db, workspace_id=workspace.id, query=clean_topic[:120], max_results=3
    )
    for vid in yt_res.get("videos", []):
        references.append(
            {
                "title": f"YouTube: {vid.get('title', '')}",
                "url": vid.get("url"),
                "source_date": vid.get("published_at") or now_iso,
                "source_type": "youtube_trend_signal",
                "excerpt": (vid.get("description") or "")[:240],
                "confidence_score": 0.82,
            }
        )

    docs = (
        await db.execute(select(BrandDocument).where(BrandDocument.workspace_id == workspace.id))
    ).scalars().all()
    brand_summary = "\n".join(f"- {d.doc_type}: {d.content_md[:240]}" for d in docs)

    has_live_sources = bool(references)
    base_score = 0.84 if ingested_urls else (0.72 if references else 0.35)
    overall_confidence = _confidence_bucket(base_score)
    top_label = (
        EvidenceLabel.VERIFIED.value
        if ingested_urls or citations
        else EvidenceLabel.UNKNOWN_INSUFFICIENT_DATA.value
    )

    def _fallback_findings() -> str:
        findings: list[dict[str, Any]] = []
        comp_refs = [r for r in references if r["source_type"] == "live_competitor_crawl"]
        kb_refs = [r for r in references if r["source_type"] != "live_competitor_crawl"]

        if "industry" in areas:
            findings.append(
                {
                    "category": "industry",
                    "finding": (
                        f"Industry analysis for {workspace.industry} ({workspace.target_geography}) focused on '{clean_topic}'."
                        + (f" Grounded across {len(references)} workspace/web source(s)." if references else " No external industry reports ingested yet.")
                    ),
                    "evidence_label": EvidenceLabel.VERIFIED.value if references else EvidenceLabel.ESTIMATED.value,
                    "confidence_level": _confidence_bucket(0.78 if references else 0.45),
                    "confidence_score": 0.78 if references else 0.45,
                    "source_date": references[0]["source_date"] if references else now_iso,
                    "references": references[:2],
                }
            )
        if "competitors" in areas:
            if comp_refs:
                comp_names = ", ".join(r["title"][:60] for r in comp_refs)
                findings.append(
                    {
                        "category": "competitors",
                        "finding": f"Analyzed {len(comp_refs)} live competitor page(s): {comp_names}. Differentiate via omnichannel execution and verifiable proof.",
                        "evidence_label": EvidenceLabel.VERIFIED.value,
                        "confidence_level": "high",
                        "confidence_score": 0.88,
                        "source_date": comp_refs[0]["source_date"],
                        "references": comp_refs,
                    }
                )
            else:
                findings.append(
                    {
                        "category": "competitors",
                        "finding": (
                            "No live competitor URLs were successfully crawled in this run; direct competitor positioning remains unverified."
                            + (f" Fetch issues: {'; '.join(fetch_errors)}" if fetch_errors else "")
                        ),
                        "evidence_label": EvidenceLabel.UNKNOWN_INSUFFICIENT_DATA.value,
                        "confidence_level": "low",
                        "confidence_score": 0.3,
                        "source_date": now_iso,
                        "references": [],
                    }
                )
        if "target_audience" in areas:
            findings.append(
                {
                    "category": "target_audience",
                    "finding": (
                        f"Primary audience segment: {workspace.brand_audience or 'Not yet explicitly specified in workspace profile'}. "
                        "Prioritize problem-aware hooks and localized proof."
                    ),
                    "evidence_label": EvidenceLabel.VERIFIED.value if workspace.brand_audience else EvidenceLabel.ESTIMATED.value,
                    "confidence_level": _confidence_bucket(0.8 if workspace.brand_audience else 0.5),
                    "confidence_score": 0.8 if workspace.brand_audience else 0.5,
                    "source_date": now_iso,
                    "references": kb_refs[:2],
                }
            )
        if "market_trends" in areas:
            findings.append(
                {
                    "category": "market_trends",
                    "finding": (
                        f"Search & AI discovery (SEO + GEO) paired with short-form video and offline QR attribution show strong synergy for '{clean_topic}'."
                    ),
                    "evidence_label": EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                    "confidence_level": "medium",
                    "confidence_score": 0.68,
                    "source_date": references[0]["source_date"] if references else now_iso,
                    "references": references[:2],
                }
            )
        if "opportunities" in areas:
            opportunities = [
                f"Capture AI search citations (llms.txt + FAQ schema) around '{clean_topic}' before competitors optimize for GEO.",
                f"Combine digital creator storytelling ({workspace.primary_platform}) with tracked offline QR/local activations in {workspace.target_geography}.",
                "Convert verified audience pain points from Knowledge Brain transcripts into 3-angle video + print campaigns.",
            ]
            findings.append(
                {
                    "category": "opportunities",
                    "finding": opportunities[0],
                    "evidence_label": EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                    "confidence_level": "medium",
                    "confidence_score": 0.72,
                    "source_date": now_iso,
                    "references": references[:2],
                }
            )
        else:
            opportunities = []

        if not findings:
            findings.append(
                {
                    "category": areas[0] if areas else "general",
                    "finding": f"Market analysis for '{clean_topic}' ({workspace.industry}, {workspace.target_geography}) across focus areas: {', '.join(areas)}.",
                    "evidence_label": EvidenceLabel.ESTIMATED.value,
                    "confidence_level": "low",
                    "confidence_score": 0.45,
                    "source_date": now_iso,
                    "references": references[:2],
                }
            )
        return json.dumps({"findings": findings, "opportunities": opportunities})

    resp = await model_router.complete(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are Project Brahmastra's Live Market Research Agent. Analyze industry, competitors, "
                    "target audience, market trends, and marketing opportunities ONLY from supplied references. "
                    "Never invent citations or stats. Return strict JSON with keys: "
                    "findings (list of {category, finding, evidence_label, confidence_level, confidence_score, source_date, references}), "
                    "opportunities (list of strings)."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Workspace: {workspace.name} | Industry: {workspace.industry} | Geography: {workspace.target_geography}\n"
                    f"Topic: {clean_topic}\nFocus Areas: {areas}\n"
                    f"Brand Context:\n{brand_summary[:1800]}\n"
                    f"Collected Web/Knowledge References:\n{json.dumps(references[:8], ensure_ascii=False)}"
                ),
            },
        ],
        tier=ModelTier.REASONING,
        response_format={"type": "json_object"},
        fallback_builder=_fallback_findings,
    )

    try:
        parsed = json.loads(resp.content)
        findings_list = parsed.get("findings") or []
        opportunities_list = parsed.get("opportunities") or []
        if not findings_list:
            raise ValueError("Empty findings")
    except Exception:
        if not model_router.settings.should_fallback_on_llm_error:
            raise
        parsed = json.loads(_fallback_findings())
        findings_list = parsed["findings"]
        opportunities_list = parsed["opportunities"]

    if update_competitor_doc and has_live_sources:
        doc_lines = [
            f"# Competitor & Market Research — {workspace.name}",
            f"*Last Researched:* `{now_iso}` | *Overall Confidence:* `{overall_confidence}`",
            "",
            "## Key Findings",
        ]
        for f in findings_list:
            doc_lines.append(
                f"- **[{f.get('category', 'research').title()}]** ({f.get('evidence_label')}, confidence `{f.get('confidence_level')}`): {f.get('finding')}"
            )
        doc_lines.extend(["", "## References"])
        for r in references[:6]:
            doc_lines.append(f"- [{r.get('title')}]({r.get('url') or '#'}) — `{r.get('source_date')}`")

        await upsert_brand_document(
            db,
            workspace_id=workspace.id,
            doc_type="competitor_analysis",
            title="Competitor & Category Analysis",
            content_md="\n".join(doc_lines),
            evidence_label=top_label,
            source_urls=ingested_urls or [r["url"] for r in references if r.get("url")][:5],
        )

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    report = MarketResearchReport(
        workspace_id=workspace.id,
        created_by=user_id,
        query_topic=clean_topic,
        competitor_urls_json=ingested_urls or urls_to_fetch,
        findings_json=findings_list,
        opportunities_json=opportunities_list,
        references_json=references,
        overall_confidence=overall_confidence,
        evidence_label=top_label,
        model_used=resp.model,
        cost_usd=resp.cost_usd,
        latency_ms=latency_ms,
    )
    db.add(report)
    await db.flush()
    return report
