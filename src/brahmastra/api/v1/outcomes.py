"""Shared Performance Intelligence & Learning Loop routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.database import get_db
from brahmastra.models.entities import User
from brahmastra.schemas.api import PerformanceOutcomeCreate, PerformanceOutcomeOut
from brahmastra.services.credits import record_audit_event
from brahmastra.services.learning_loop import (
    create_performance_outcome,
    get_workspace_learning_summary,
)

router = APIRouter(prefix="/outcomes", tags=["Performance Learning Loop"])


@router.post("/record", response_model=PerformanceOutcomeOut, status_code=status.HTTP_201_CREATED)
async def record_outcome(
    payload: PerformanceOutcomeCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> object:
    """Log digital or offline campaign/video outcomes and extract lessons for future runs."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    outcome = await create_performance_outcome(
        db,
        workspace_id=ws.id,
        campaign_id=payload.campaign_id,
        video_concept_id=payload.video_concept_id,
        channel_type=payload.channel_type,
        measurement_method=payload.measurement_method,
        hypothesis_summary=payload.hypothesis_summary,
        metrics=payload.metrics,
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="performance_outcome_recorded",
        resource_type="performance_outcome",
        resource_id=outcome.id,
        details={"assessment": outcome.outcome_assessment, "method": payload.measurement_method},
    )
    await db.commit()
    await db.refresh(outcome)
    return outcome


@router.get("/summary/{workspace_id}")
async def get_learning_summary(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return outcome variance breakdown, recent lessons, and recorded experiments."""
    await require_workspace_access(workspace_id, current_user, db)
    summary = await get_workspace_learning_summary(db, workspace_id)
    return {
        "workspace_id": workspace_id,
        "total_outcomes": summary["total_outcomes"],
        "assessment_breakdown": summary["assessment_breakdown"],
        "recent_lessons": summary["recent_lessons"],
        "outcomes": [PerformanceOutcomeOut.model_validate(o).model_dump() for o in summary["outcomes"]],
    }
