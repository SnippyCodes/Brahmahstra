"""FastAPI dependencies for authentication, organization/brand tenant isolation, and compiled graphs."""

import re
import uuid
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.core.database import get_db, set_rls_org_context, set_rls_user_context
from brahmastra.core.security import decode_access_token
from brahmastra.models.entities import (
    Organization,
    OrganizationMembership,
    User,
    Workspace,
    WorkspaceMember,
)

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate caller from Bearer JWT and load User row."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
        )
    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    await set_rls_user_context(db, user.id)
    return user


async def require_organization_access(
    organization_id: str,
    user: User,
    db: AsyncSession,
    *,
    allowed_roles: tuple[str, ...] = ("owner", "admin", "member", "viewer"),
) -> tuple[Organization, OrganizationMembership]:
    """Verify organization access strictly from authenticated identity and membership."""
    membership = (
        await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not belong to this organization",
        )
    if membership.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Organization role '{membership.role}' lacks permission for this action",
        )
    org = (
        await db.execute(select(Organization).where(Organization.id == organization_id))
    ).scalar_one_or_none()
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    await set_rls_org_context(db, organization_id)
    return org, membership


async def verify_workspace_access_for_user_id(
    workspace_id: str,
    user_id: str,
    db: AsyncSession,
    *,
    allowed_roles: tuple[str, ...] = ("owner", "editor", "reviewer", "viewer"),
) -> tuple[Workspace, WorkspaceMember]:
    """Enforce multi-tenant brand workspace membership and role boundaries by user_id."""
    workspace = (
        await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    ).scalar_one_or_none()
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")

    membership = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if membership is not None:
        if membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{membership.role}' lacks permission for this operation",
            )
        await set_rls_org_context(db, workspace.organization_id)
        return workspace, membership

    # Agency organization owners/admins retain delegated access across org brands
    if workspace.organization_id:
        org_membership = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == workspace.organization_id,
                    OrganizationMembership.user_id == user_id,
                    OrganizationMembership.role.in_(("owner", "admin")),
                )
            )
        ).scalar_one_or_none()
        if org_membership is not None:
            synthetic = WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user_id,
                role="owner" if org_membership.role == "owner" else "editor",
            )
            if synthetic.role not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role '{synthetic.role}' lacks permission for this operation",
                )
            await set_rls_org_context(db, workspace.organization_id)
            return workspace, synthetic

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have access to this workspace",
    )


async def require_workspace_access(
    workspace_id: str,
    user: User,
    db: AsyncSession,
    *,
    allowed_roles: tuple[str, ...] = ("owner", "editor", "reviewer", "viewer"),
) -> tuple[Workspace, WorkspaceMember]:
    """Enforce strict multi-tenant brand workspace membership and role boundaries."""
    return await verify_workspace_access_for_user_id(
        workspace_id,
        user.id,
        db,
        allowed_roles=allowed_roles,
    )


def get_video_research_graph(request: Request) -> Any:
    """Retrieve the startup-compiled LangGraph video research workflow."""
    return request.app.state.video_research_graph


def get_boardroom_graph(request: Request) -> Any:
    """Retrieve the startup-compiled LangGraph 7-step AI Boardroom workflow."""
    return request.app.state.boardroom_graph


async def ensure_user_organization(
    db: AsyncSession,
    user: User,
    *,
    plan_tier: str = "free",
) -> str:
    """Return the caller's existing organization_id or create a default personal/agency org."""
    existing_mem = (
        await db.execute(
            select(OrganizationMembership).where(OrganizationMembership.user_id == user.id)
        )
    ).scalars().first()
    if existing_mem is not None:
        return existing_mem.organization_id

    base = re.sub(r"[^a-z0-9]+", "-", f"{user.full_name}-org".lower()).strip("-") or "org"
    default_org = Organization(
        owner_id=user.id,
        name=f"{user.full_name}'s Organization",
        slug=f"{base[:48]}-{uuid.uuid4().hex[:6]}",
        plan_tier=plan_tier,
    )
    db.add(default_org)
    await db.flush()
    db.add(
        OrganizationMembership(
            organization_id=default_org.id,
            user_id=user.id,
            role="owner",
        )
    )
    return default_org.id
