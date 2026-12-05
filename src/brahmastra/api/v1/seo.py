"""Live SEO, Technical, and GEO Audit API routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.database import get_db
from brahmastra.core.epistemic import EvidenceLabel
from brahmastra.models.entities import ActionQueueItem, SeoAudit, User
from brahmastra.schemas.api import SeoAuditOut, SeoAuditRequest
from brahmastra.services.credits import charge_workspace_credits, record_audit_event
from brahmastra.services.seo_auditor import run_live_seo_audit

router = APIRouter(prefix="/seo", tags=["SEO & GEO Audits"])


@router.post("/audit", response_model=SeoAuditOut, status_code=status.HTTP_201_CREATED)
async def run_seo_geo_audit(
    payload: SeoAuditRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SeoAudit:
    """Run a live SEO, Technical, and GEO audit and queue top fixes for human approval."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    try:
        result = await run_live_seo_audit(payload.target_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    audit = SeoAudit(
        workspace_id=ws.id,
        target_url=result["target_url"],
        seo_score=result["seo_score"],
        geo_score=result["geo_score"],
        technical_score=result["technical_score"],
        ttfb_ms=result["ttfb_ms"],
        page_size_bytes=result["page_size_bytes"],
        summary_json=result["summary"],
        issues_json=result["issues"],
        passed_checks_json=result["passed_checks"],
        llms_txt_content=result["llms_txt_generated"],
    )
    db.add(audit)
    await db.flush()

    if payload.queue_top_fixes:
        for issue in result["issues"][:3]:
            db.add(
                ActionQueueItem(
                    workspace_id=ws.id,
                    agent_name="seo_geo_agent",
                    item_type=f"{issue['category']}_fix",
                    channel_category="digital",
                    platform="website",
                    title=f"[{issue['severity'].upper()}] {issue['message']}",
                    payload_json={
                        "target_url": result["target_url"],
                        "code": issue["code"],
                        "recommended_fix": issue["fix"],
                    },
                    evidence_label=EvidenceLabel.VERIFIED.value,
                    sources_json=[{"url": result["target_url"], "audited_at": result["audited_at"]}],
                )
            )

    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type="seo_geo_audit",
        latency_ms=result["ttfb_ms"],
        metadata={"target_url": result["target_url"], "seo_score": result["seo_score"]},
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="seo_audit_executed",
        resource_type="seo_audit",
        resource_id=audit.id,
        details={"target_url": result["target_url"], "issues_count": len(result["issues"])},
    )
    await db.commit()
    await db.refresh(audit)
    return audit


@router.get("/audits/{workspace_id}", response_model=list[SeoAuditOut])
async def list_workspace_audits(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SeoAudit]:
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(SeoAudit)
            .where(SeoAudit.workspace_id == workspace_id)
            .order_by(SeoAudit.created_at.desc())
        )
    ).scalars().all()
    return list(rows)
