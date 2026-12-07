"""Human-in-the-loop Action Queue (Agents Feed / To Do) with idempotent execution gates."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.database import get_db
from brahmastra.models.entities import ActionQueueItem, User
from brahmastra.schemas.api import ActionApprovalRequest, ActionQueueOut, ActionTaskUpdateRequest
from brahmastra.services.credits import record_audit_event

router = APIRouter(prefix="/approvals", tags=["Human-in-the-Loop Approvals"])


async def _load_queue_item(item_id: str, db: AsyncSession) -> ActionQueueItem:
    item = (
        await db.execute(select(ActionQueueItem).where(ActionQueueItem.id == item_id))
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue item not found")
    return item


@router.get("/queue/{workspace_id}", response_model=list[ActionQueueOut])
async def list_action_queue(
    workspace_id: str,
    status_filter: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ActionQueueItem]:
    """List Agents Feed / To Do items awaiting human review or already processed."""
    await require_workspace_access(workspace_id, current_user, db)
    q = select(ActionQueueItem).where(ActionQueueItem.workspace_id == workspace_id)
    if status_filter:
        q = q.where(ActionQueueItem.approval_status == status_filter)
    q = q.order_by(ActionQueueItem.created_at.desc())
    return list((await db.execute(q)).scalars().all())


@router.post("/queue/{item_id}/approve", response_model=ActionQueueOut)
async def approve_action_item(
    item_id: str,
    payload: ActionApprovalRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ActionQueueItem:
    """Approve an agent recommendation before execution/handoff."""
    item = await _load_queue_item(item_id, db)
    await require_workspace_access(
        item.workspace_id, current_user, db, allowed_roles=("owner", "editor", "reviewer")
    )
    if item.approval_status == "executed":
        return item

    item.approval_status = "approved"
    item.approved_by = current_user.id
    item.approved_at = datetime.now(UTC)
    if payload.note:
        item.execution_result_json = {**item.execution_result_json, "approval_note": payload.note}

    await record_audit_event(
        db,
        workspace_id=item.workspace_id,
        actor_id=current_user.id,
        event_type="action_item_approved",
        resource_type="action_queue_item",
        resource_id=item.id,
        details={"title": item.title, "note": payload.note},
    )
    await db.commit()
    await db.refresh(item)
    return item


@router.post("/queue/{item_id}/reject", response_model=ActionQueueOut)
async def reject_action_item(
    item_id: str,
    payload: ActionApprovalRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ActionQueueItem:
    """Reject a queued recommendation so it is never executed."""
    item = await _load_queue_item(item_id, db)
    await require_workspace_access(
        item.workspace_id, current_user, db, allowed_roles=("owner", "editor", "reviewer")
    )
    if item.approval_status == "executed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot reject an already executed item",
        )

    item.approval_status = "rejected"
    item.approved_by = current_user.id
    item.approved_at = datetime.now(UTC)
    item.execution_result_json = {"rejection_note": payload.note}

    await record_audit_event(
        db,
        workspace_id=item.workspace_id,
        actor_id=current_user.id,
        event_type="action_item_rejected",
        resource_type="action_queue_item",
        resource_id=item.id,
        details={"title": item.title, "note": payload.note},
    )
    await db.commit()
    await db.refresh(item)
    return item


@router.post("/queue/{item_id}/execute", response_model=ActionQueueOut)
async def execute_approved_item(
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ActionQueueItem:
    """Idempotently hand off/execute an already-approved action item."""
    item = await _load_queue_item(item_id, db)
    await require_workspace_access(
        item.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    if item.approval_status == "executed":
        return item  # Idempotent replay protection
    if item.approval_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Human approval required before execution (current status: '{item.approval_status}')",
        )

    item.approval_status = "executed"
    item.execution_result_json = {
        **item.execution_result_json,
        "handoff_status": "handoff_brief_ready",
        "mode": "handoff_brief",
        "live_execution": False,
        "idempotency_key": item.idempotency_key,
        "executed_at": datetime.now(UTC).isoformat(),
        "adapter": item.platform,
    }

    await record_audit_event(
        db,
        workspace_id=item.workspace_id,
        actor_id=current_user.id,
        event_type="action_item_executed",
        resource_type="action_queue_item",
        resource_id=item.id,
        details={"platform": item.platform, "idempotency_key": item.idempotency_key},
    )
    await db.commit()
    await db.refresh(item)
    return item


@router.patch("/queue/{item_id}/task", response_model=ActionQueueOut)
async def update_execution_task(
    item_id: str,
    payload: ActionTaskUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ActionQueueItem:
    """Assign responsibility, update progress, manage deadlines & review deliverables."""
    item = await _load_queue_item(item_id, db)
    await require_workspace_access(
        item.workspace_id, current_user, db, allowed_roles=("owner", "editor", "reviewer")
    )
    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        setattr(item, field_name, value)

    await record_audit_event(
        db,
        workspace_id=item.workspace_id,
        actor_id=current_user.id,
        event_type="action_task_updated",
        resource_type="action_queue_item",
        resource_id=item.id,
        details={"updated_fields": list(updates.keys()), "progress_status": item.progress_status},
    )
    await db.commit()
    await db.refresh(item)
    return item
