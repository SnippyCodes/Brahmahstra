"""Multi-tenant workspace, team sharing, brand context docs, and website onboarding routes."""

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import (
    get_current_user,
    require_organization_access,
    require_workspace_access,
)
from brahmastra.core.database import get_db, set_rls_org_context
from brahmastra.models.entities import (
    BrandDocument,
    Organization,
    OrganizationMembership,
    User,
    Workspace,
    WorkspaceMember,
)
from brahmastra.schemas.api import (
    BrandDocumentOut,
    BrandDocumentUpdate,
    OnboardBusinessProfileRequest,
    OnboardWebsiteRequest,
    WorkspaceCreate,
    WorkspaceInviteRequest,
    WorkspaceOut,
    WorkspaceUpdate,
)
from brahmastra.services.credits import charge_workspace_credits, record_audit_event
from brahmastra.services.onboarding import (
    BRAND_DOC_TYPES,
    onboard_workspace_from_profile,
    onboard_workspace_from_website,
    upsert_brand_document,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces & Brand Brain"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "workspace"
    return f"{base[:48]}-{uuid.uuid4().hex[:6]}"


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Workspace:
    """Create an isolated brand workspace scoped to a verified organization tenant."""
    if payload.organization_id:
        org, _ = await require_organization_access(
            payload.organization_id,
            current_user,
            db,
            allowed_roles=("owner", "admin", "member"),
        )
        org_id = org.id
    else:
        # Derive or create caller's default organization from authenticated identity
        existing_mem = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == current_user.id
                )
            )
        ).scalars().first()
        if existing_mem is not None:
            org_id = existing_mem.organization_id
        else:
            default_org = Organization(
                owner_id=current_user.id,
                name=f"{current_user.full_name}'s Organization",
                slug=_slugify(f"{current_user.full_name}-org"),
                plan_tier=payload.plan_tier,
            )
            db.add(default_org)
            await db.flush()
            db.add(
                OrganizationMembership(
                    organization_id=default_org.id,
                    user_id=current_user.id,
                    role="owner",
                )
            )
            org_id = default_org.id

    await set_rls_org_context(db, org_id)
    ws = Workspace(
        organization_id=org_id,
        owner_id=current_user.id,
        name=payload.name.strip(),
        slug=_slugify(payload.name),
        website_url=payload.website_url,
        industry=payload.industry,
        primary_platform=payload.primary_platform,
        target_geography=payload.target_geography,
        brand_audience=payload.brand_audience,
        monthly_budget_inr=payload.monthly_budget_inr,
        plan_tier=payload.plan_tier,
    )
    db.add(ws)
    await db.flush()

    member = WorkspaceMember(workspace_id=ws.id, user_id=current_user.id, role="owner")
    db.add(member)

    for doc_type, doc_title in BRAND_DOC_TYPES:
        db.add(
            BrandDocument(
                workspace_id=ws.id,
                doc_type=doc_type,
                title=doc_title,
                content_md=f"# {doc_title} — {ws.name}\n\n_Pending onboarding or manual edit._\n",
                version=1,
                evidence_label="Unknown / insufficient data",
            )
        )

    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="workspace_created",
        resource_type="workspace",
        resource_id=ws.id,
        details={"name": ws.name, "plan_tier": ws.plan_tier},
    )
    await db.commit()
    await db.refresh(ws)
    return ws


@router.get("", response_model=list[WorkspaceOut])
async def list_workspaces(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Workspace]:
    """List all workspaces accessible to the authenticated user."""
    q = (
        select(Workspace)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == current_user.id)
        .order_by(Workspace.created_at.desc())
    )
    return list((await db.execute(q)).scalars().all())


@router.get("/{workspace_id}", response_model=WorkspaceOut)
async def get_workspace(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Workspace:
    ws, _ = await require_workspace_access(workspace_id, current_user, db)
    return ws


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
async def update_workspace(
    workspace_id: str,
    payload: WorkspaceUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Workspace:
    ws, _ = await require_workspace_access(
        workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ws, field, value)
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="workspace_updated",
        resource_type="workspace",
        resource_id=ws.id,
        details={"updated_fields": list(payload.model_dump(exclude_unset=True).keys())},
    )
    await db.commit()
    await db.refresh(ws)
    return ws


@router.post("/{workspace_id}/invite", status_code=status.HTTP_201_CREATED)
async def invite_member(
    workspace_id: str,
    payload: WorkspaceInviteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Grant workspace access to an existing registered teammate with scoped role."""
    ws, _ = await require_workspace_access(
        workspace_id, current_user, db, allowed_roles=("owner",)
    )
    target_user = (
        await db.execute(select(User).where(User.email == payload.email.strip().lower()))
    ).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teammate must register an account before joining workspace",
        )

    existing = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == ws.id,
                WorkspaceMember.user_id == target_user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.role = payload.role
    else:
        db.add(WorkspaceMember(workspace_id=ws.id, user_id=target_user.id, role=payload.role))

    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="member_invited",
        resource_type="workspace_member",
        resource_id=target_user.id,
        details={"email": target_user.email, "role": payload.role},
    )
    await db.commit()
    return {"workspace_id": ws.id, "user_id": target_user.id, "role": payload.role}


@router.post("/{workspace_id}/onboard-url")
async def onboard_from_website(
    workspace_id: str,
    payload: OnboardWebsiteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Crawl live site, run SEO/GEO baseline, ingest knowledge, and synthesize 7 Brand Docs."""
    ws, _ = await require_workspace_access(
        workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    try:
        result = await onboard_workspace_from_website(
            db, workspace=ws, website_url=payload.website_url
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type="website_refresh",
        cost_usd=result["cost_usd"],
        model_used=result["model_used"],
        latency_ms=result["latency_ms"],
        metadata={"website_url": result["audit"]["target_url"]},
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="workspace_onboarded",
        resource_type="workspace",
        resource_id=ws.id,
        details={"audit_id": result["audit_id"], "ingested_urls": result["ingested_urls"]},
    )
    await db.commit()

    return {
        "workspace_id": ws.id,
        "audit_id": result["audit_id"],
        "scores": {
            "seo": result["audit"]["seo_score"],
            "geo": result["audit"]["geo_score"],
            "technical": result["audit"]["technical_score"],
        },
        "ingested_urls": result["ingested_urls"],
        "documents": [BrandDocumentOut.model_validate(d).model_dump() for d in result["documents"]],
        "credit_balance": ws.credit_balance,
    }


@router.post("/{workspace_id}/onboard-profile")
async def onboard_from_business_profile(
    workspace_id: str,
    payload: OnboardBusinessProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create 7 Brand Context Docs from structured business info without requiring a website URL."""
    ws, _ = await require_workspace_access(
        workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    result = await onboard_workspace_from_profile(
        db,
        workspace=ws,
        business_description=payload.business_description,
        products_services=payload.products_services,
        target_audience=payload.target_audience,
        industry=payload.industry,
        positioning=payload.positioning,
        existing_marketing_presence=payload.existing_marketing_presence,
        competitors=payload.competitors,
        target_geography=payload.target_geography,
        monthly_budget_inr=payload.monthly_budget_inr,
    )
    await charge_workspace_credits(
        db,
        workspace=ws,
        user_id=current_user.id,
        action_type="profile_onboarding",
        cost_usd=result["cost_usd"],
        model_used=result["model_used"],
        latency_ms=result["latency_ms"],
        metadata={"source_id": result["source_id"]},
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="workspace_profile_onboarded",
        resource_type="workspace",
        resource_id=ws.id,
        details={"source_id": result["source_id"]},
    )
    await db.commit()
    return {
        "workspace_id": ws.id,
        "source_id": result["source_id"],
        "documents": [BrandDocumentOut.model_validate(d).model_dump() for d in result["documents"]],
        "credit_balance": ws.credit_balance,
    }


@router.get("/{workspace_id}/documents", response_model=list[BrandDocumentOut])
async def list_brand_documents(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BrandDocument]:
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(BrandDocument)
            .where(BrandDocument.workspace_id == workspace_id)
            .order_by(BrandDocument.doc_type)
        )
    ).scalars().all()
    return list(rows)


@router.put("/{workspace_id}/documents/{doc_type}", response_model=BrandDocumentOut)
async def update_brand_document(
    workspace_id: str,
    doc_type: str,
    payload: BrandDocumentUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BrandDocument:
    ws, _ = await require_workspace_access(
        workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    doc = await upsert_brand_document(
        db,
        workspace_id=ws.id,
        doc_type=doc_type,
        title=payload.title or doc_type.replace("_", " ").title(),
        content_md=payload.content_md,
        evidence_label=payload.evidence_label,
    )
    await record_audit_event(
        db,
        workspace_id=ws.id,
        actor_id=current_user.id,
        event_type="brand_doc_edited",
        resource_type="brand_document",
        resource_id=doc.id,
        details={"doc_type": doc_type, "version": doc.version},
    )
    await db.commit()
    await db.refresh(doc)
    return doc
