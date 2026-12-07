"""Deterministic Demo Mode workspace seed & reset endpoint for frontend agency walkthroughs."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import ensure_user_organization, get_current_user
from brahmastra.core.database import get_db, set_rls_org_context
from brahmastra.core.epistemic import EvidenceLabel
from brahmastra.models.entities import (
    ActionQueueItem,
    BrandDocument,
    Campaign,
    CreativeAsset,
    MarketResearchReport,
    PerformanceOutcome,
    SeoAudit,
    User,
    Workspace,
    WorkspaceMember,
)
from brahmastra.services.credits import record_audit_event
from brahmastra.services.onboarding import BRAND_DOC_TYPES

router = APIRouter(prefix="/demo", tags=["Demo Mode"])


@router.post("/reset", status_code=status.HTTP_201_CREATED)
async def reset_demo_workspace(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Reset or create a deterministic demo client workspace without spending LLM credits."""
    org_id = await ensure_user_organization(db, current_user, plan_tier="agency")
    await set_rls_org_context(db, org_id)

    demo_slug = f"demo-{current_user.id[:8]}"
    existing = (
        await db.execute(select(Workspace).where(Workspace.slug == demo_slug))
    ).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
        await db.flush()

    ws = Workspace(
        organization_id=org_id,
        owner_id=current_user.id,
        name="DesiCraft Coffee (Demo)",
        slug=demo_slug,
        website_url="https://desicraft.example.com",
        industry="Specialty Coffee & D2C",
        primary_platform="youtube",
        target_geography="Bengaluru & Mumbai, India",
        brand_audience="Urban specialty coffee drinkers and boutique cafe founders aged 22-40",
        monthly_budget_inr=120000.0,
        plan_tier="agency",
    )
    db.add(ws)
    await db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=current_user.id, role="owner"))

    doc_bodies = {
        "product_information": "# Product & Channel Information — DesiCraft Coffee\n\n- **Core SKU:** Chikmagalur single-origin beans & cold-brew trial kits.\n- **Channels:** YouTube, Instagram Reels, SEO/GEO, local cafe pop-ups.",
        "marketing_strategy": "# 30-Day Marketing Strategy\n\n1. Fix missing `/llms.txt` & FAQ schema.\n2. Launch 60s Farm-to-Cup YouTube/Reels series.\n3. Run QR-tracked cafe tasting pop-ups in Indiranagar & Bandra.",
        "competitor_analysis": "# Competitor & Category Analysis\n\n- Competitors index heavily on paid social; low GEO readiness and weak farm-traceability proof.",
        "brand_voice": "# Brand Voice & Messaging Guidelines\n\n- Warm, craft-obsessed, transparent about harvest dates and roast profiles. Avoid generic hype.",
        "content_calendar": "# Content Strategy & Calendar\n\n- Weekly flagship YouTube teardown + 3 short-form reels + 2 QR print flyers.",
        "design_guide": "# Visual & Creative Design Guide\n\n- High-contrast roast-bag hero, clean sans-serif titles (<= 6 words on OOH), QR bottom-right.",
        "llms_txt": "# DesiCraft Coffee\n\n> Single-origin Indian specialty coffee.\n\n- [Shop Trial Kits](https://desicraft.example.com/kits)",
    }
    for doc_type, doc_title in BRAND_DOC_TYPES:
        db.add(
            BrandDocument(
                workspace_id=ws.id,
                doc_type=doc_type,
                title=doc_title,
                content_md=doc_bodies.get(doc_type, f"# {doc_title}"),
                version=1,
                evidence_label=EvidenceLabel.VERIFIED.value
                if doc_type == "product_information"
                else EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                source_urls=["https://desicraft.example.com"],
            )
        )

    db.add(
        SeoAudit(
            workspace_id=ws.id,
            target_url="https://desicraft.example.com",
            seo_score=84,
            geo_score=58,
            technical_score=88,
            ttfb_ms=245.0,
            page_size_bytes=48200,
            summary_json={"title": "DesiCraft Coffee — Farm-Traceable Beans", "word_count": 640},
            issues_json=[
                {"category": "geo", "severity": "high", "code": "missing_llms_txt", "message": "Missing /llms.txt AI-crawler index.", "fix": "Publish /llms.txt summarizing SKUs and pricing."},
                {"category": "geo", "severity": "high", "code": "missing_structured_data", "message": "No Product/FAQPage JSON-LD detected.", "fix": "Add Product JSON-LD schema."},
            ],
            passed_checks_json=["Single clear H1 heading present", "Mobile viewport meta tag present"],
            llms_txt_content=doc_bodies["llms_txt"],
        )
    )

    now_iso = datetime.now(UTC).isoformat()
    db.add(
        MarketResearchReport(
            workspace_id=ws.id,
            created_by=current_user.id,
            query_topic="Specialty coffee D2C & offline tasting activations",
            competitor_urls_json=["https://desicraft.example.com"],
            findings_json=[
                {
                    "category": "competitors",
                    "finding": "Top regional D2C coffee brands under-invest in AI search (GEO) and QR-tracked cafe sampling.",
                    "evidence_label": EvidenceLabel.VERIFIED.value,
                    "confidence_level": "high",
                    "confidence_score": 0.86,
                    "source_date": now_iso,
                    "references": [],
                }
            ],
            opportunities_json=["Capture AI search queries via /llms.txt + FAQ schema", "Pair Reels demos with Indiranagar QR standees"],
            references_json=[{"title": "DesiCraft Homepage", "url": "https://desicraft.example.com", "source_date": now_iso}],
            overall_confidence="high",
            evidence_label=EvidenceLabel.VERIFIED.value,
            model_used="deterministic-demo-seed",
        )
    )

    campaign = Campaign(
        workspace_id=ws.id,
        created_by=current_user.id,
        title="Bengaluru & Mumbai Omnichannel Roast Launch (Demo)",
        objective="Drive 1,000 trial kit orders across Bengaluru & Mumbai in 30 days",
        target_audience=ws.brand_audience,
        budget_inr=120000.0,
        status="awaiting_approval",
        workflow_stage="coordinate",
        boardroom_used=True,
        strategy_json={
            "boardroom_deliberation": {
                "synthesized_recommendation": "Lead with 60s Farm-to-Cup storytelling + GEO fixes, reinforced by QR-tracked weekend cafe tastings.",
                "dissent": "Avoid broad OOH billboards until 14-day QR conversion rate exceeds 8%.",
                "perspectives": [
                    {"role": "AI CMO", "stance": "Sequence GEO/SEO foundation before scaling paid retargeting."},
                    {"role": "Critical Reviewer", "stance": "Cap offline print to 2 high-footfall neighborhoods first."},
                ],
            },
            "reviewer_validation": {"passed": True, "reviewer_role": "Reviewer Agent"},
        },
        channel_mix_json={
            "digital_channels": [
                {"channel": "Social media marketing", "priority": "primary"},
                {"channel": "Search engine optimization (SEO)", "priority": "primary"},
                {"channel": "Paid advertising", "priority": "secondary"},
            ],
            "traditional_physical_channels": [
                {"channel": "Events and exhibitions", "priority": "primary"},
                {"channel": "Brochures, flyers and pamphlets", "priority": "primary"},
            ],
            "budget_scenarios": [
                {"scenario": "Lean", "monthly_inr": 48000, "digital_share_percent": 75, "traditional_share_percent": 25},
                {"scenario": "Balanced", "monthly_inr": 120000, "digital_share_percent": 65, "traditional_share_percent": 35},
                {"scenario": "Scale", "monthly_inr": 240000, "digital_share_percent": 55, "traditional_share_percent": 45},
            ],
        },
        briefs_json=[{"title": "60s Farm-to-Cup Video Brief", "channel_category": "digital"}],
        epistemic_summary_json={"verified_facts_count": 2, "human_approval_required": True},
    )
    db.add(campaign)
    await db.flush()

    db.add_all(
        [
            ActionQueueItem(
                workspace_id=ws.id,
                campaign_id=campaign.id,
                agent_name="seo_geo_agent",
                item_type="geo_fix",
                channel_category="digital",
                platform="website",
                title="[HIGH] Publish /llms.txt AI-crawler index",
                payload_json={"recommended_fix": "Deploy /llms.txt at site root"},
                evidence_label=EvidenceLabel.VERIFIED.value,
                approval_status="pending_review",
                progress_status="todo",
            ),
            ActionQueueItem(
                workspace_id=ws.id,
                campaign_id=campaign.id,
                agent_name="offline_coordinator",
                item_type="offline_activation",
                channel_category="traditional",
                platform="events_print_qr",
                title="Indiranagar Cafe Pop-Up QR Standee Brief",
                payload_json={"utm_medium": "qr-code", "headline_max_6_words": "Fresh Chikmagalur Roast Ready"},
                evidence_label=EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                approval_status="approved",
                progress_status="in_review",
                assignee_name="Riya (Growth Lead)",
            ),
            ActionQueueItem(
                workspace_id=ws.id,
                campaign_id=campaign.id,
                agent_name="video_research_agent",
                item_type="video_brief",
                channel_category="digital",
                platform="youtube",
                title="60s Farm-to-Cup Brewing Breakdown",
                payload_json={"duration_seconds": 60},
                evidence_label=EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
                approval_status="executed",
                progress_status="completed",
                execution_result_json={
                    "handoff_status": "handoff_brief_ready",
                    "mode": "handoff_brief",
                    "live_execution": False,
                    "adapter": "youtube",
                },
            ),
        ]
    )

    db.add(
        CreativeAsset(
            workspace_id=ws.id,
            campaign_id=campaign.id,
            asset_type="campaign_kit",
            channel_category="omnichannel",
            target_format="full_kit",
            title="Farm-to-Cup 60s Challenge (Demo Kit)",
            concept_summary="Brew cafe-grade single-origin espresso at home in 60 seconds.",
            brand_identity_alignment_json={"brand_name": ws.name},
            content_json={
                "advertising_copy": {"headline": "Cafe Espresso From Home", "cta_button": "Try Starter Kit"},
                "billboard_brief": {"headline_max_6_words": "Farm-Traceable Coffee In 60s"},
            },
            production_checklist_json=["Verify Brand Voice tone", "Attach unique QR/UTM link"],
            evidence_label=EvidenceLabel.STRATEGIC_RECOMMENDATION.value,
            model_used="deterministic-demo-seed",
        )
    )

    db.add(
        PerformanceOutcome(
            workspace_id=ws.id,
            campaign_id=campaign.id,
            channel_type="traditional",
            measurement_method="qr_code_and_paid_ads",
            hypothesis_summary="Weekend cafe QR standees convert tasters into online trial kits",
            metrics_json={"target_value": 100, "actual_value": 118, "ad_spend": 35000, "clicks": 820, "leads": 190, "conversions": 118, "qr_scans": 240, "revenue": 141600},
            outcome_assessment="exceeded",
            lessons_learned_json=["QR standees at partner cafes exceeded conversion target by 18%."],
            next_recommendations_json=["Expand QR standee format to 3 Bandra partner cafes."],
        )
    )

    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="demo_workspace_reset",
        resource_type="workspace",
        resource_id=ws.id,
        details={"mode": "deterministic_demo_seed"},
    )
    await db.commit()
    return {
        "workspace_id": ws.id,
        "organization_id": org_id,
        "campaign_id": campaign.id,
        "reset": True,
        "mode": "deterministic_demo_seed",
    }
