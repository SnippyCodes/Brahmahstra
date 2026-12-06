"""Live Market Research Agent API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.database import get_db
from brahmastra.models.entities import MarketResearchReport, User
from brahmastra.schemas.api import MarketResearchOut, MarketResearchRequest
from brahmastra.services.credits import (
    charge_workspace_credits,
    ensure_sufficient_credits,
    record_audit_event,
)
from brahmastra.services.market_research import run_live_market_research

router = APIRouter(prefix="/research", tags=["Live Market Research Agent"])


@router.post("/market", response_model=MarketResearchOut, status_code=status.HTTP_201_CREATED)
async def execute_market_research(
    payload: MarketResearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MarketResearchReport:
    """Run Live Market Research Agent with references, source dates, and confidence levels."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    ensure_sufficient_credits(ws, "market_research")
    report = await run_live_market_research(
        db,
        workspace=ws,
        user_id=current_user.id,
        topic=payload.topic,
        competitor_urls=payload.competitor_urls,
        focus_areas=payload.focus_areas,
        update_competitor_doc=payload.update_competitor_doc,
    )
    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type="market_research",
        cost_usd=report.cost_usd,
        model_used=report.model_used,
        latency_ms=report.latency_ms,
        metadata={"report_id": report.id, "topic": report.query_topic},
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="market_research_completed",
        resource_type="market_research_report",
        resource_id=report.id,
        details={
            "topic": report.query_topic,
            "references_count": len(report.references_json),
            "confidence": report.overall_confidence,
        },
    )
    await db.commit()
    await db.refresh(report)
    return report


@router.get("/reports/{workspace_id}", response_model=list[MarketResearchOut])
async def list_market_research_reports(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MarketResearchReport]:
    """List saved Live Market Research reports for a workspace."""
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(MarketResearchReport)
            .where(MarketResearchReport.workspace_id == workspace_id)
            .order_by(MarketResearchReport.created_at.desc())
        )
    ).scalars().all()
    return list(rows)
