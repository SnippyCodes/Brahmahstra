"""Creative & Production Studio API routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.database import get_db
from brahmastra.models.entities import CreativeAsset, User
from brahmastra.schemas.api import (
    CreativeAdaptRequest,
    CreativeAssetOut,
    CreativeStudioGenerateRequest,
)
from brahmastra.services.creative_studio import (
    adapt_concept_across_formats,
    generate_creative_kit,
)
from brahmastra.services.credits import (
    charge_workspace_credits,
    ensure_sufficient_credits,
    record_audit_event,
)

router = APIRouter(prefix="/creative", tags=["Creative & Production Studio"])


@router.post("/generate", response_model=CreativeAssetOut, status_code=status.HTTP_201_CREATED)
async def generate_studio_kit(
    payload: CreativeStudioGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreativeAsset:
    """Generate campaign concepts, ad copy, video/radio scripts, billboard briefs, storyboards & checklists."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    ensure_sufficient_credits(ws, "creative_studio")
    asset = await generate_creative_kit(
        db,
        workspace=ws,
        campaign_id=payload.campaign_id,
        title=payload.title,
        campaign_concept=payload.campaign_concept,
        target_audience=payload.target_audience,
        key_message=payload.key_message,
        channels=payload.channels,
    )
    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type="creative_studio",
        cost_usd=asset.cost_usd,
        model_used=asset.model_used,
        metadata={"asset_id": asset.id, "asset_type": asset.asset_type},
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="creative_kit_generated",
        resource_type="creative_asset",
        resource_id=asset.id,
        details={"title": asset.title},
    )
    await db.commit()
    await db.refresh(asset)
    return asset


@router.post("/adapt", response_model=list[CreativeAssetOut], status_code=status.HTTP_201_CREATED)
async def adapt_concept_formats(
    payload: CreativeAdaptRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CreativeAsset]:
    """Adapt one campaign concept across digital and traditional formats keeping brand identity consistent."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    ensure_sufficient_credits(ws, "creative_studio")
    if payload.source_asset_id:
        parent = (
            await db.execute(
                select(CreativeAsset).where(
                    CreativeAsset.id == payload.source_asset_id,
                    CreativeAsset.workspace_id == ws.id,
                )
            )
        ).scalar_one_or_none()
        if parent is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Source creative asset not found in workspace",
            )

    assets = await adapt_concept_across_formats(
        db,
        workspace=ws,
        source_asset_id=payload.source_asset_id,
        title=payload.title,
        campaign_concept=payload.campaign_concept,
        target_formats=payload.target_formats,
    )
    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type="creative_studio",
        cost_usd=sum(a.cost_usd for a in assets),
        model_used=assets[0].model_used if assets else "system",
        metadata={"formats": payload.target_formats, "count": len(assets)},
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="creative_concept_adapted",
        resource_type="creative_asset",
        resource_id=assets[0].id,
        details={"formats": payload.target_formats, "count": len(assets)},
    )
    await db.commit()
    for a in assets:
        await db.refresh(a)
    return assets


@router.get("/assets/{workspace_id}", response_model=list[CreativeAssetOut])
async def list_creative_assets(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CreativeAsset]:
    """List generated and adapted creative deliverables for a workspace."""
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(CreativeAsset)
            .where(CreativeAsset.workspace_id == workspace_id)
            .order_by(CreativeAsset.created_at.desc())
        )
    ).scalars().all()
    return list(rows)
