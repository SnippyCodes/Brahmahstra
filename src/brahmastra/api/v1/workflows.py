"""AI Boardroom & 7-Step Signature Workflow routes."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import (
    get_boardroom_graph,
    get_current_user,
    require_workspace_access,
)
from brahmastra.core.database import get_db
from brahmastra.models.entities import (
    ActionQueueItem,
    BrandDocument,
    Campaign,
    MarketResearchReport,
    SeoAudit,
    User,
)
from brahmastra.schemas.api import BoardroomRunRequest, CampaignOut
from brahmastra.services.boardroom import BoardroomState, run_boardroom_workflow
from brahmastra.services.credits import (
    charge_workspace_credits,
    ensure_sufficient_credits,
    record_audit_event,
)
from brahmastra.services.knowledge_brain import search_knowledge_sources
from brahmastra.services.learning_loop import get_workspace_learning_summary

router = APIRouter(prefix="/workflows", tags=["AI Boardroom & Campaign Workflows"])


@router.post("/boardroom/run", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
async def run_signature_workflow(
    payload: BoardroomRunRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    graph: Any = Depends(get_boardroom_graph),
) -> Campaign:
    """Execute Project Brahmastra's 7-step workflow and queue deliverables for human approval."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    ensure_sufficient_credits(ws, "boardroom_campaign")

    docs = (
        await db.execute(select(BrandDocument).where(BrandDocument.workspace_id == ws.id))
    ).scalars().all()
    brand_md = "\n\n".join(f"### {d.title}\n{d.content_md[:500]}" for d in docs)

    citations = await search_knowledge_sources(
        db, workspace_id=ws.id, query=payload.objective, limit=5
    )

    latest_audit = (
        await db.execute(
            select(SeoAudit)
            .where(SeoAudit.workspace_id == ws.id)
            .order_by(SeoAudit.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    seo_summary = (
        {
            "target_url": latest_audit.target_url,
            "seo_score": latest_audit.seo_score,
            "geo_score": latest_audit.geo_score,
            "technical_score": latest_audit.technical_score,
        }
        if latest_audit
        else {}
    )

    learning = await get_workspace_learning_summary(db, ws.id)
    latest_research = (
        await db.execute(
            select(MarketResearchReport)
            .where(MarketResearchReport.workspace_id == ws.id)
            .order_by(MarketResearchReport.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    initial_state = BoardroomState(
        workspace_name=ws.name,
        website_url=ws.website_url,
        industry=ws.industry,
        target_geography=ws.target_geography,
        objective=payload.objective.strip(),
        target_audience=payload.target_audience.strip() or ws.brand_audience,
        budget_inr=payload.budget_inr or float(ws.monthly_budget_inr or 0.0),
        constraints=payload.constraints,
        use_boardroom=payload.use_boardroom,
        brand_context_md=brand_md,
        citations=[c.model_dump() for c in citations],
        market_research_findings=latest_research.findings_json if latest_research else [],
        latest_seo_summary=seo_summary,
        past_lessons=learning["recent_lessons"],
    )

    out = await run_boardroom_workflow(graph, initial_state)

    campaign = Campaign(
        workspace_id=ws.id,
        created_by=current_user.id,
        title=payload.title.strip(),
        objective=payload.objective.strip(),
        target_audience=payload.target_audience.strip() or ws.brand_audience,
        budget_inr=payload.budget_inr or float(ws.monthly_budget_inr or 0.0),
        status="awaiting_approval",
        workflow_stage="coordinate",
        boardroom_used=payload.use_boardroom,
        strategy_json={
            "context_profile": out.get("context_profile", {}),
            "research_findings": out.get("research_findings", []),
            "boardroom_deliberation": out.get("boardroom_deliberation", {}),
            "reviewer_validation": out.get("reviewer_validation", {}),
        },
        channel_mix_json=out.get("channel_plan", {}),
        briefs_json=out.get("creative_briefs", []),
        epistemic_summary_json=out.get("epistemic_summary", {}),
        total_cost_usd=float(out.get("total_cost_usd") or 0.0),
        total_latency_ms=float(out.get("total_latency_ms") or 0.0),
    )
    db.add(campaign)
    await db.flush()

    for q_item in out.get("proposed_queue_items", []):
        db.add(
            ActionQueueItem(
                workspace_id=ws.id,
                campaign_id=campaign.id,
                agent_name=q_item["agent_name"],
                item_type=q_item["item_type"],
                channel_category=q_item["channel_category"],
                platform=q_item["platform"],
                title=q_item["title"],
                payload_json=q_item["payload"],
                evidence_label=q_item["evidence_label"],
                sources_json=[c.model_dump() for c in citations[:3]],
                approval_status="pending_review",
            )
        )

    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type="boardroom_campaign",
        cost_usd=campaign.total_cost_usd,
        model_used=",".join(out.get("models_used") or ["local"]),
        latency_ms=campaign.total_latency_ms,
        metadata={"campaign_id": campaign.id, "boardroom_used": payload.use_boardroom},
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="boardroom_campaign_generated",
        resource_type="campaign",
        resource_id=campaign.id,
        details={"title": campaign.title, "queued_actions": len(out.get("proposed_queue_items", []))},
    )
    await db.commit()
    await db.refresh(campaign)
    return campaign


@router.get("/campaigns/{workspace_id}", response_model=list[CampaignOut])
async def list_campaigns(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Campaign]:
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(Campaign)
            .where(Campaign.workspace_id == workspace_id)
            .order_by(Campaign.created_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.get("/campaign/{campaign_id}", response_model=CampaignOut)
async def get_campaign(
    campaign_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Campaign:
    campaign = (
        await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    ).scalar_one_or_none()
    if campaign is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    await require_workspace_access(campaign.workspace_id, current_user, db)
    return campaign
