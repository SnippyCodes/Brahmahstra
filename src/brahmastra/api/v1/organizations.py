"""Organization (agency/business tenant) management and brand listing routes."""

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_organization_access
from brahmastra.core.database import get_db
from brahmastra.models.entities import (
    Organization,
    OrganizationMembership,
    User,
    Workspace,
)
from brahmastra.schemas.api import (
    OrganizationCreate,
    OrganizationInviteRequest,
    OrganizationOut,
    WorkspaceOut,
)
from brahmastra.services.credits import record_audit_event

router = APIRouter(prefix="/organizations", tags=["Organizations & Multi-Tenancy"])


def _org_slug(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "org"
    return f"{base[:48]}-{uuid.uuid4().hex[:6]}"


@router.post("", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Organization:
    """Create a multi-brand agency or business organization owned by the caller."""
    org = Organization(
        owner_id=current_user.id,
        name=payload.name.strip(),
        slug=_org_slug(payload.name),
        plan_tier=payload.plan_tier,
    )
    db.add(org)
    await db.flush()
    db.add(OrganizationMembership(organization_id=org.id, user_id=current_user.id, role="owner"))
    await db.commit()
    await db.refresh(org)
    return org


@router.get("", response_model=list[OrganizationOut])
async def list_my_organizations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Organization]:
    """List organizations derived strictly from the caller's authenticated memberships."""
    q = (
        select(Organization)
        .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
        .where(OrganizationMembership.user_id == current_user.id)
        .order_by(Organization.created_at.desc())
    )
    return list((await db.execute(q)).scalars().all())


@router.post("/{organization_id}/invite", status_code=status.HTTP_201_CREATED)
async def invite_organization_member(
    organization_id: str,
    payload: OrganizationInviteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Grant organization-level membership to an existing registered user."""
    org, _ = await require_organization_access(
        organization_id, current_user, db, allowed_roles=("owner", "admin")
    )
    target = (
        await db.execute(select(User).where(User.email == payload.email.strip().lower()))
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teammate must register an account before joining organization",
        )

    existing = (
        await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.user_id == target.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.role = payload.role
    else:
        db.add(
            OrganizationMembership(
                organization_id=org.id, user_id=target.id, role=payload.role
            )
        )
    await db.commit()
    return {"organization_id": org.id, "user_id": target.id, "role": payload.role}


@router.get("/{organization_id}/brands", response_model=list[WorkspaceOut])
async def list_organization_brands(
    organization_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Workspace]:
    """List all client brand workspaces inside an authorized organization."""
    org, _ = await require_organization_access(organization_id, current_user, db)
    rows = (
        await db.execute(
            select(Workspace)
            .where(Workspace.organization_id == org.id)
            .order_by(Workspace.created_at.desc())
        )
    ).scalars().all()
    if rows:
        await record_audit_event(
            db,
            workspace_id=rows[0].id,
            actor_id=current_user.id,
            event_type="organization_brands_listed",
            resource_type="organization",
            resource_id=org.id,
            details={"brand_count": len(rows)},
        )
        await db.commit()
    return list(rows)
