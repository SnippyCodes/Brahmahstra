"""Knowledge Brain API routes: ingest URLs/text/transcripts and search with citations."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.database import get_db
from brahmastra.models.entities import KnowledgeSource, User
from brahmastra.schemas.api import IngestTextRequest, IngestUrlRequest, KnowledgeSourceOut
from brahmastra.services.credits import record_audit_event
from brahmastra.services.knowledge_brain import (
    ingest_text_source,
    ingest_url_source,
    search_knowledge_sources,
)

router = APIRouter(prefix="/knowledge", tags=["Knowledge Brain"])


@router.post("/ingest-url", response_model=KnowledgeSourceOut, status_code=status.HTTP_201_CREATED)
async def ingest_url(
    payload: IngestUrlRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSource:
    """Crawl a public webpage and ingest clean content into workspace Knowledge Brain."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    try:
        src, created = await ingest_url_source(
            db,
            workspace_id=ws.id,
            url=payload.url,
            source_type=payload.source_type,
            consent_scope=payload.consent_scope,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if created:
        await record_audit_event(
            db,
            workspace_id=ws.id,
            actor_id=current_user.id,
            event_type="knowledge_url_ingested",
            resource_type="knowledge_source",
            resource_id=src.id,
            details={"url": src.url, "source_type": src.source_type},
        )
    await db.commit()
    await db.refresh(src)
    return src


@router.post("/ingest-text", response_model=KnowledgeSourceOut, status_code=status.HTTP_201_CREATED)
async def ingest_text(
    payload: IngestTextRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSource:
    """Ingest a transcript, podcast notes, brief, or research text into Knowledge Brain."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    try:
        src, created = await ingest_text_source(
            db,
            workspace_id=ws.id,
            title=payload.title,
            content=payload.content,
            source_type=payload.source_type,
            url=payload.url,
            consent_scope=payload.consent_scope,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if created:
        await record_audit_event(
            db,
            workspace_id=ws.id,
            actor_id=current_user.id,
            event_type="knowledge_text_ingested",
            resource_type="knowledge_source",
            resource_id=src.id,
            details={"title": src.title, "source_type": src.source_type},
        )
    await db.commit()
    await db.refresh(src)
    return src


@router.get("/sources/{workspace_id}", response_model=list[KnowledgeSourceOut])
async def list_sources(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeSource]:
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(KnowledgeSource)
            .where(KnowledgeSource.workspace_id == workspace_id)
            .order_by(KnowledgeSource.fetched_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.get("/search/{workspace_id}")
async def search_sources(
    workspace_id: str,
    q: str = Query(..., min_length=1),
    limit: int = Query(default=5, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Retrieve cited knowledge snippets scoped strictly to the requested workspace."""
    await require_workspace_access(workspace_id, current_user, db)
    citations = await search_knowledge_sources(db, workspace_id=workspace_id, query=q, limit=limit)
    return {"workspace_id": workspace_id, "query": q, "citations": [c.model_dump() for c in citations]}
