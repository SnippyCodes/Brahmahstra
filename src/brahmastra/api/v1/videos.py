"""Content Brain: video production concepts pipeline and launch format library."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.database import get_db
from brahmastra.models.entities import User, VideoConcept
from brahmastra.schemas.api import (
    VideoConceptCreate,
    VideoConceptOut,
    VideoConceptStageUpdate,
)
from brahmastra.services.video_research import CURATED_VIDEO_FORMATS

router = APIRouter(prefix="/videos", tags=["Content Brain & Video Pipeline"])


@router.get("/launch-library")
async def get_curated_video_formats(
    category: str | None = Query(default=None),
) -> dict:
    """Browse curated creator & launch video format blueprints (inspired by Okara Launch Library)."""
    items = CURATED_VIDEO_FORMATS
    if category:
        items = [f for f in items if f["category"].lower() == category.strip().lower()]
    return {
        "total": len(items),
        "categories": sorted({f["category"] for f in CURATED_VIDEO_FORMATS}),
        "formats": items,
    }


@router.post("/concepts", response_model=VideoConceptOut, status_code=status.HTTP_201_CREATED)
async def create_video_concept(
    payload: VideoConceptCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VideoConcept:
    """Save a researched video angle into the Content Brain lifecycle pipeline."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    concept = VideoConcept(
        workspace_id=ws.id,
        source_session_id=payload.source_session_id,
        title=payload.title.strip(),
        topic=payload.topic.strip(),
        target_platform=payload.target_platform,
        stage="idea",
        hooks_json=payload.hooks,
        angle=payload.angle,
        script_outline=payload.script_outline,
        storyboard_json=payload.storyboard,
        packaging_json=payload.packaging,
        repurposing_json=payload.repurposing,
        evidence_label=payload.evidence_label,
        citations_json=payload.citations,
    )
    db.add(concept)
    await db.commit()
    await db.refresh(concept)
    return concept


@router.get("/concepts/{workspace_id}", response_model=list[VideoConceptOut])
async def list_video_concepts(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[VideoConcept]:
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(VideoConcept)
            .where(VideoConcept.workspace_id == workspace_id)
            .order_by(VideoConcept.created_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.patch("/concepts/{concept_id}/stage", response_model=VideoConceptOut)
async def update_video_concept_stage(
    concept_id: str,
    payload: VideoConceptStageUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VideoConcept:
    concept = (
        await db.execute(select(VideoConcept).where(VideoConcept.id == concept_id))
    ).scalar_one_or_none()
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video concept not found")

    await require_workspace_access(
        concept.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    concept.stage = payload.stage
    await db.commit()
    await db.refresh(concept)
    return concept
