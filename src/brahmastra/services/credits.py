"""Shared credit ledger, telemetry, and governance audit logging helpers."""

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.models.entities import AuditLog, CreditTransaction, Workspace

# Published credit cost schedule aligned with Comp.md & cost-control rules
CREDIT_COSTS: dict[str, int] = {
    "seo_geo_audit": 10,
    "website_refresh": 10,
    "profile_onboarding": 5,
    "market_research": 8,
    "boardroom_campaign": 20,
    "creative_studio": 10,
    "video_research_turn": 2,
    "ai_cmo_turn": 2,
    "article_generation": 18,
    "x_post": 5,
    "linkedin_post": 7,
    "reddit_reply": 8,
    "hacker_news_pitch": 9,
    "mcp_tool_call": 1,
}


def ensure_sufficient_credits(
    workspace: Workspace,
    action_type: str,
    credits: int | None = None,
) -> int:
    """Fail fast with 402 before expensive LLM/crawl work when balance is insufficient."""
    # shortcut: non-locking pre-flight check; exact-boundary races still guarded by atomic SQL in charge_workspace_credits
    amount = CREDIT_COSTS.get(action_type, 1) if credits is None else credits
    if amount > 0 and workspace.credit_balance < amount:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Insufficient workspace credits ({workspace.credit_balance} remaining, "
                f"{amount} required for '{action_type}'). Top up credits or upgrade plan."
            ),
        )
    return amount


async def charge_workspace_credits(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str | None,
    action_type: str,
    credits: int | None = None,
    cost_usd: float = 0.0,
    model_used: str = "system",
    latency_ms: float = 0.0,
    metadata: dict[str, Any] | None = None,
) -> CreditTransaction:
    """Atomically deduct credits from a workspace if sufficient balance exists and log telemetry."""
    amount = CREDIT_COSTS.get(action_type, 1) if credits is None else credits
    if amount > 0:
        stmt = (
            update(Workspace)
            .where(Workspace.id == workspace.id, Workspace.credit_balance >= amount)
            .values(credit_balance=Workspace.credit_balance - amount)
            .returning(Workspace.credit_balance)
        )
        new_balance = (await db.execute(stmt)).scalar_one_or_none()
        if new_balance is None:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    f"Insufficient workspace credits ({workspace.credit_balance} remaining, "
                    f"{amount} required for '{action_type}'). Top up credits or upgrade plan."
                ),
            )
    elif amount < 0:
        stmt = (
            update(Workspace)
            .where(Workspace.id == workspace.id)
            .values(credit_balance=Workspace.credit_balance - amount)
            .returning(Workspace.credit_balance)
        )
        new_balance = (await db.execute(stmt)).scalar_one()
    else:
        new_balance = workspace.credit_balance

    workspace.credit_balance = int(new_balance)
    tx = CreditTransaction(
        workspace_id=workspace.id,
        user_id=user_id,
        action_type=action_type,
        credits_delta=-amount,
        balance_after=int(new_balance),
        cost_usd=round(cost_usd, 6),
        model_used=model_used,
        latency_ms=round(latency_ms, 2),
        metadata_json=metadata or {},
    )
    db.add(tx)
    return tx


async def record_audit_event(
    db: AsyncSession,
    *,
    workspace_id: str,
    actor_id: str | None,
    event_type: str,
    resource_type: str,
    resource_id: str,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable governance audit log record."""
    entry = AuditLog(
        workspace_id=workspace_id,
        actor_id=actor_id,
        event_type=event_type,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=details or {},
    )
    db.add(entry)
    return entry
