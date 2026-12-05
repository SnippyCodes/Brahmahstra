"""Website-led onboarding service generating Okara-style editable Brand Context Docs."""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.core.aws import s3_artifact_store
from brahmastra.core.epistemic import EvidenceLabel
from brahmastra.core.llm import ModelTier, model_router
from brahmastra.models.entities import BrandDocument, SeoAudit, Workspace
from brahmastra.services.knowledge_brain import ingest_text_source, ingest_url_source
from brahmastra.services.seo_auditor import run_live_seo_audit

BRAND_DOC_TYPES: tuple[tuple[str, str], ...] = (
    ("product_information", "Product & Channel Information"),
    ("marketing_strategy", "30-Day Marketing Strategy"),
    ("competitor_analysis", "Competitor & Category Analysis"),
    ("brand_voice", "Brand Voice & Messaging Guidelines"),
    ("content_calendar", "Content Strategy & Calendar"),
    ("design_guide", "Visual & Creative Design Guide"),
    ("llms_txt", "llms.txt AI Discovery Index"),
)


async def upsert_brand_document(
    db: AsyncSession,
    *,
    workspace_id: str,
    doc_type: str,
    title: str,
    content_md: str,
    evidence_label: str,
    source_urls: list[str] | None = None,
) -> BrandDocument:
    """Create or version-increment a workspace brand context Markdown document."""
    existing = (
        await db.execute(
            select(BrandDocument).where(
                BrandDocument.workspace_id == workspace_id,
                BrandDocument.doc_type == doc_type,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.title = title
        existing.content_md = content_md
        existing.version += 1
        existing.evidence_label = evidence_label
        existing.source_urls = source_urls or existing.source_urls
        await db.flush()
        return existing

    doc = BrandDocument(
        workspace_id=workspace_id,
        doc_type=doc_type,
        title=title,
        content_md=content_md,
        version=1,
        evidence_label=evidence_label,
        source_urls=source_urls or [],
    )
    db.add(doc)
    await db.flush()
    return doc


async def onboard_workspace_from_website(
    db: AsyncSession,
    *,
    workspace: Workspace,
    website_url: str,
    allow_local: bool | None = None,
) -> dict[str, Any]:
    """Crawl website, persist SEO/GEO audit + knowledge sources, and synthesize 7 Brand Docs."""
    start = time.perf_counter()
    audit_data = await run_live_seo_audit(website_url, allow_local=allow_local)
    target_url = audit_data["target_url"]
    workspace.website_url = target_url

    # Save audit snapshot
    audit_row = SeoAudit(
        workspace_id=workspace.id,
        target_url=target_url,
        seo_score=audit_data["seo_score"],
        geo_score=audit_data["geo_score"],
        technical_score=audit_data["technical_score"],
        ttfb_ms=audit_data["ttfb_ms"],
        page_size_bytes=audit_data["page_size_bytes"],
        summary_json=audit_data["summary"],
        issues_json=audit_data["issues"],
        passed_checks_json=audit_data["passed_checks"],
        llms_txt_content=audit_data["llms_txt_generated"],
    )
    db.add(audit_row)

    # Ingest homepage + up to 2 high-signal internal pages (pricing/about/features)
    ingested_urls: list[str] = []
    try:
        src, _ = await ingest_url_source(
            db,
            workspace_id=workspace.id,
            url=target_url,
            source_type="webpage",
            allow_local=allow_local,
        )
        ingested_urls.append(src.url or target_url)
    except Exception:
        pass

    candidate_links = [
        link
        for link in audit_data["summary"].get("internal_links_sample", [])
        if any(k in link.lower() for k in ("pricing", "about", "feature", "product", "blog"))
    ][:2]
    for link in candidate_links:
        try:
            sub_src, _ = await ingest_url_source(
                db,
                workspace_id=workspace.id,
                url=link,
                source_type="webpage",
                allow_local=allow_local,
            )
            ingested_urls.append(sub_src.url or link)
        except Exception:
            continue

    summary = audit_data["summary"]
    parsed_host = urlparse(target_url).netloc or workspace.name
    site_title = summary.get("title") or workspace.name
    meta_desc = summary.get("meta_description") or workspace.brand_audience or "Not explicitly stated on homepage."
    h1_text = ", ".join(summary.get("h1") or []) or "Missing H1"

    def _build_default_docs() -> dict[str, tuple[str, str]]:
        return {
            "product_information": (
                EvidenceLabel.VERIFIED.value,
                f"# Product & Channel Information — {workspace.name}\n\n"
                f"- **Source URL:** {target_url}\n"
                f"- **Detected Headline / Title:** {site_title}\n"
                f"- **Primary H1:** {h1_text}\n"
                f"- **Value Summary:** {meta_desc}\n"
                f"- **Target Geography:** {workspace.target_geography}\n"
                f"- **Primary Platform Focus:** {workspace.primary_platform}\n"
                f"- **Missing Information:** Verify exact pricing tiers, conversion targets, and offline partners.\n",
            ),
            "marketing_strategy": (
                EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                f"# 30-Day Marketing Strategy — {workspace.name}\n\n"
                f"## Current Baseline\n"
                f"- SEO Score: **{audit_data['seo_score']}/100** | GEO Score: **{audit_data['geo_score']}/100** | Technical: **{audit_data['technical_score']}/100**\n\n"
                f"## Recommended Channel Sequence (Digital + Traditional)\n"
                f"1. **Fix Foundation (Week 1):** Resolve {len(audit_data['issues'])} detected SEO/GEO issues and deploy `/llms.txt`.\n"
                f"2. **Creator Video & Search Engine (Weeks 2-3):** Research high-intent audience questions via Video Research Copilot and publish pillar long-form + short-form clips.\n"
                f"3. **Omnichannel Extension (Week 4):** Pair digital distribution with targeted community outreach, events/QR activations, or partner referrals.\n",
            ),
            "competitor_analysis": (
                EvidenceLabel.UNKNOWN_INSUFFICIENT_DATA.value,
                f"# Competitor & Category Analysis — {workspace.name}\n\n"
                f"- **Current Status:** Live homepage crawled ({parsed_host}), but direct competitor URLs have not yet been supplied.\n"
                f"- **Next Action:** Ingest 2-3 competitor URLs or channels into the Knowledge Brain to unlock comparative positioning and content gap detection.\n",
            ),
            "brand_voice": (
                EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                f"# Brand Voice & Messaging Guidelines — {workspace.name}\n\n"
                f"- **Voice Profile:** Clear, evidence-backed, creator-authentic, zero hype.\n"
                f"- **Audience:** {workspace.brand_audience or 'Target audience pending confirmation'}\n"
                f"- **Do:** Cite sources, lead with tangible outcomes, state assumptions openly.\n"
                f"- **Avoid:** Unverified virality guarantees, generic AI filler phrases.\n",
            ),
            "content_calendar": (
                EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                f"# Content Strategy & 30-Day Calendar — {workspace.name}\n\n"
                f"- **Pillar 1 (Search & AI Answer Capture):** Bottom-of-funnel comparison + 'How to' guides answering buyer/viewer questions.\n"
                f"- **Pillar 2 (Video & Creator Storytelling):** Weekly flagship YouTube/long-form breakdown repurposed into Shorts/Reels, X threads, and LinkedIn posts.\n"
                f"- **Pillar 3 (Proof & Outcomes):** Case studies and before/after experiment teardowns.\n",
            ),
            "design_guide": (
                EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                f"# Visual & Creative Design Guide — {workspace.name}\n\n"
                f"- **Thumbnails & Social Cards:** High-contrast typography (max 4 words), clear focal subject, consistent brand accent.\n"
                f"- **Video Framing:** Hook visually within first 2 seconds; support 16:9 flagship and 9:16 vertical repurposing.\n",
            ),
            "llms_txt": (
                EvidenceLabel.VERIFIED.value,
                audit_data["llms_txt_generated"],
            ),
        }

    default_docs = _build_default_docs()

    # Optional LLM enrichment of marketing_strategy when live API key is available
    llm_cost = 0.0
    llm_model = "deterministic-local-synthesizer"
    if model_router.settings.has_live_llm:
        resp = await model_router.complete(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an AI CMO synthesizing a concise, evidence-grounded 30-day "
                        "digital + offline marketing strategy in Markdown based only on observed crawl facts."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Brand: {workspace.name}\nURL: {target_url}\nTitle: {site_title}\n"
                        f"Meta: {meta_desc}\nH1: {h1_text}\nIndustry: {workspace.industry}\n"
                        f"Primary Platform: {workspace.primary_platform}\n"
                        f"SEO/GEO/Tech scores: {audit_data['seo_score']}/{audit_data['geo_score']}/{audit_data['technical_score']}\n"
                        f"Top Issues: {[i['message'] for i in audit_data['issues'][:5]]}"
                    ),
                },
            ],
            tier=ModelTier.REASONING,
            fallback_builder=lambda: default_docs["marketing_strategy"][1],
        )
        if not resp.used_fallback_synthesizer and resp.content.strip():
            default_docs["marketing_strategy"] = (
                EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                resp.content.strip(),
            )
            llm_cost = resp.cost_usd
            llm_model = resp.model

    saved_docs: list[BrandDocument] = []
    for doc_type, doc_title in BRAND_DOC_TYPES:
        label, md_content = default_docs[doc_type]
        doc = await upsert_brand_document(
            db,
            workspace_id=workspace.id,
            doc_type=doc_type,
            title=doc_title,
            content_md=md_content,
            evidence_label=label,
            source_urls=ingested_urls or [target_url],
        )
        saved_docs.append(doc)

    # Archive audit snapshot to S3 when AWS_S3_BUCKET is configured
    s3_uri = await s3_artifact_store.put_json(
        key=f"workspaces/{workspace.id}/audits/{audit_row.id}.json",
        payload=audit_data,
    )

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return {
        "workspace_id": workspace.id,
        "audit_id": audit_row.id,
        "s3_snapshot_uri": s3_uri,
        "audit": audit_data,
        "ingested_urls": ingested_urls,
        "documents": saved_docs,
        "model_used": llm_model,
        "cost_usd": llm_cost,
        "latency_ms": latency_ms,
    }


async def onboard_workspace_from_profile(
    db: AsyncSession,
    *,
    workspace: Workspace,
    business_description: str,
    products_services: list[str],
    target_audience: str = "",
    industry: str = "",
    positioning: str = "",
    existing_marketing_presence: list[str] | None = None,
    competitors: list[str] | None = None,
    target_geography: str = "",
    monthly_budget_inr: float | None = None,
) -> dict[str, Any]:
    """Synthesize 7 Brand Context Docs from structured business info when no URL is supplied."""
    start = time.perf_counter()
    if industry.strip():
        workspace.industry = industry.strip()
    if target_audience.strip():
        workspace.brand_audience = target_audience.strip()
    if target_geography.strip():
        workspace.target_geography = target_geography.strip()
    if monthly_budget_inr is not None:
        workspace.monthly_budget_inr = monthly_budget_inr

    presence = [p.strip() for p in (existing_marketing_presence or []) if p.strip()]
    competitor_list = [c.strip() for c in (competitors or []) if c.strip()]
    products = [p.strip() for p in products_services if p.strip()]
    audience_text = workspace.brand_audience or "Target customers pending refinement"
    positioning_text = positioning.strip() or "Differentiated value proposition from workspace brief"

    profile_summary = (
        f"Business: {workspace.name}\n"
        f"Industry: {workspace.industry}\n"
        f"Geography: {workspace.target_geography}\n"
        f"Description: {business_description.strip()}\n"
        f"Products/Services: {', '.join(products) if products else 'See business description'}\n"
        f"Target Audience: {audience_text}\n"
        f"Positioning: {positioning_text}\n"
        f"Existing Marketing Presence: {', '.join(presence) if presence else 'None reported yet'}\n"
        f"Competitors: {', '.join(competitor_list) if competitor_list else 'None supplied yet'}"
    )

    src, _ = await ingest_text_source(
        db,
        workspace_id=workspace.id,
        title=f"Business Profile Intake: {workspace.name}",
        content=profile_summary,
        source_type="business_profile",
    )

    default_docs: dict[str, tuple[str, str]] = {
        "product_information": (
            EvidenceLabel.VERIFIED.value,
            f"# Product & Channel Information — {workspace.name}\n\n"
            f"- **Business Summary:** {business_description.strip()}\n"
            f"- **Products & Services:** {', '.join(products) if products else 'Captured in business summary'}\n"
            f"- **Positioning:** {positioning_text}\n"
            f"- **Industry & Geography:** {workspace.industry} | {workspace.target_geography}\n"
            f"- **Existing Marketing Presence:** {', '.join(presence) if presence else 'Starting from baseline'}\n",
        ),
        "marketing_strategy": (
            EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
            f"# 30-Day Marketing Strategy — {workspace.name}\n\n"
            f"- **Core Audience:** {audience_text}\n"
            f"- **Positioning Hook:** {positioning_text}\n"
            f"- **Omnichannel Launch Path:** Pair foundational digital presence ({workspace.primary_platform}, SEO/GEO) "
            f"with targeted local/traditional outreach in {workspace.target_geography}.\n",
        ),
        "competitor_analysis": (
            EvidenceLabel.ESTIMATED.value if competitor_list else EvidenceLabel.UNKNOWN_INSUFFICIENT_DATA.value,
            f"# Competitor & Category Analysis — {workspace.name}\n\n"
            + (
                f"- **Named Competitors:** {', '.join(competitor_list)}\n"
                f"- **Next Action:** Run Live Market Research Agent (`/api/v1/research/market`) with competitor URLs for dated citations.\n"
                if competitor_list
                else "- **Status:** No competitor URLs or names supplied yet. Run Live Market Research Agent to benchmark competitors.\n"
            ),
        ),
        "brand_voice": (
            EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
            f"# Brand Voice & Messaging Guidelines — {workspace.name}\n\n"
            f"- **Positioning Pillar:** {positioning_text}\n"
            f"- **Audience Focus:** {audience_text}\n"
            f"- **Tone:** Clear, trustworthy, benefit-led, culturally grounded for {workspace.target_geography}.\n",
        ),
        "content_calendar": (
            EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
            f"# Content Strategy & 30-Day Calendar — {workspace.name}\n\n"
            f"- **Digital Pillars:** Educational storytelling, search-intent explainers, customer proof.\n"
            f"- **Offline / Field Pillars:** QR-tracked print handouts, local community demos, partner co-promotions.\n",
        ),
        "design_guide": (
            EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
            f"# Visual & Creative Design Guide — {workspace.name}\n\n"
            f"- **Cross-Channel Consistency:** Maintain uniform headline promise, color hierarchy, and QR/URL CTA across social, video, and print.\n",
        ),
        "llms_txt": (
            EvidenceLabel.UNKNOWN_INSUFFICIENT_DATA.value,
            f"# {workspace.name}\n\n> {business_description.strip()[:220]}\n\n"
            "Website URL not yet connected; run website onboarding once live domain is ready.\n",
        ),
    }

    llm_cost = 0.0
    llm_model = "deterministic-local-synthesizer"
    if model_router.settings.has_live_llm:
        resp = await model_router.complete(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Synthesize a concise, evidence-grounded 30-day omnichannel marketing strategy "
                        "in Markdown from the provided business profile."
                    ),
                },
                {"role": "user", "content": profile_summary},
            ],
            tier=ModelTier.REASONING,
            fallback_builder=lambda: default_docs["marketing_strategy"][1],
        )
        if not resp.used_fallback_synthesizer and resp.content.strip():
            default_docs["marketing_strategy"] = (
                EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                resp.content.strip(),
            )
            llm_cost = resp.cost_usd
            llm_model = resp.model

    saved_docs: list[BrandDocument] = []
    for doc_type, doc_title in BRAND_DOC_TYPES:
        label, md_content = default_docs[doc_type]
        doc = await upsert_brand_document(
            db,
            workspace_id=workspace.id,
            doc_type=doc_type,
            title=doc_title,
            content_md=md_content,
            evidence_label=label,
            source_urls=[f"knowledge://{src.id}"],
        )
        saved_docs.append(doc)

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return {
        "workspace_id": workspace.id,
        "source_id": src.id,
        "documents": saved_docs,
        "model_used": llm_model,
        "cost_usd": llm_cost,
        "latency_ms": latency_ms,
    }
