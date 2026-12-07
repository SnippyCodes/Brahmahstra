"""Credits, workflow cost observability, and governance audit logs."""

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.config import get_settings
from brahmastra.core.database import get_db
from brahmastra.models.entities import AuditLog, CreditTransaction, User
from brahmastra.schemas.api import CreditTopupRequest
from brahmastra.services.credits import charge_workspace_credits, record_audit_event

router = APIRouter(prefix="/telemetry", tags=["Credits, Cost & Audit Telemetry"])

TOPUP_PACKS: dict[str, tuple[int, float]] = {
    "starter": (860, 45.0),
    "growth": (2000, 90.0),
    "scale": (4600, 180.0),
}


@router.get("/credits/{workspace_id}")
async def get_credit_telemetry(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return current workspace credit balance, total AI USD spend, latency stats, and ledger."""
    ws, _ = await require_workspace_access(workspace_id, current_user, db)
    txs = (
        await db.execute(
            select(CreditTransaction)
            .where(CreditTransaction.workspace_id == ws.id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(100)
        )
    ).scalars().all()

    total_usd = round(sum(t.cost_usd for t in txs), 6)
    avg_latency = round(sum(t.latency_ms for t in txs) / len(txs), 2) if txs else 0.0
    return {
        "workspace_id": ws.id,
        "credit_balance": ws.credit_balance,
        "credit_monthly_limit": ws.credit_monthly_limit,
        "total_llm_spend_usd": total_usd,
        "average_latency_ms": avg_latency,
        "transactions": [
            {
                "id": t.id,
                "action_type": t.action_type,
                "credits_delta": t.credits_delta,
                "balance_after": t.balance_after,
                "cost_usd": t.cost_usd,
                "model_used": t.model_used,
                "latency_ms": t.latency_ms,
                "created_at": t.created_at.isoformat(),
            }
            for t in txs
        ],
    }


@router.post("/credits/{workspace_id}/topup")
async def topup_credits(
    workspace_id: str,
    payload: CreditTopupRequest,
    x_billing_secret: str | None = Header(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Add non-expiring credit top-up pack atomically after billing secret verification."""
    settings = get_settings()
    configured_secret = settings.billing_webhook_secret.strip()
    if not settings.is_dev_or_test and not configured_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Billing webhook verification is not configured on this server",
        )
    if configured_secret and (
        not x_billing_secret or not hmac.compare_digest(x_billing_secret, configured_secret)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing billing verification secret",
        )

    ws, _ = await require_workspace_access(
        workspace_id, current_user, db, allowed_roles=("owner",)
    )
    credits_added, price_usd = TOPUP_PACKS[payload.pack]
    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type=f"topup_{payload.pack}",
        credits=-credits_added,
        model_used="billing",
        metadata={"pack": payload.pack, "price_usd": price_usd},
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="credits_topped_up",
        resource_type="workspace",
        resource_id=ws.id,
        details={"pack": payload.pack, "credits_added": credits_added},
    )
    await db.commit()
    return {"workspace_id": ws.id, "credits_added": credits_added, "credit_balance": ws.credit_balance}


@router.get("/audit-logs/{workspace_id}")
async def get_audit_logs(
    workspace_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Return workspace governance audit log records."""
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.workspace_id == workspace_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "event_type": r.event_type,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "actor_id": r.actor_id,
            "details": r.details_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
