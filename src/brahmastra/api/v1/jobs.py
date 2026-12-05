"""Async background job enqueue, status polling, and Cloud Tasks worker dispatch endpoints."""

import hmac

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from brahmastra.api.deps import get_current_user, require_workspace_access
from brahmastra.core.config import get_settings
from brahmastra.core.database import async_session_factory, get_db
from brahmastra.models.entities import BackgroundJob, User
from brahmastra.schemas.api import (
    BackgroundJobEnqueueRequest,
    BackgroundJobOut,
    WorkerExecuteJobRequest,
)
from brahmastra.services.jobs import enqueue_background_job, execute_background_job

router = APIRouter(prefix="/jobs", tags=["Background Jobs & Worker"])


@router.post("/enqueue", response_model=BackgroundJobOut, status_code=status.HTTP_202_ACCEPTED)
async def enqueue_job(
    payload: BackgroundJobEnqueueRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BackgroundJob:
    """Create an async job and return 202 + job_id immediately for long-running AI/crawl tasks."""
    ws, _ = await require_workspace_access(
        payload.workspace_id, current_user, db, allowed_roles=("owner", "editor")
    )
    job, run_locally = await enqueue_background_job(
        db,
        workspace=ws,
        user_id=current_user.id,
        job_type=payload.job_type,
        payload=payload.payload,
        idempotency_key=payload.idempotency_key,
    )
    await db.commit()
    await db.refresh(job)

    if run_locally:
        session_factory = getattr(request.app.state, "session_factory", async_session_factory)
        boardroom_graph = getattr(request.app.state, "boardroom_graph", None)
        background_tasks.add_task(
            execute_background_job,
            job_id=job.id,
            workspace_id=ws.id,
            organization_id=ws.organization_id,
            session_factory=session_factory,
            boardroom_graph=boardroom_graph,
        )

    return job


@router.get("/{job_id}", response_model=BackgroundJobOut)
async def get_job_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BackgroundJob:
    """Poll job status and results while enforcing brand workspace membership."""
    job = (
        await db.execute(select(BackgroundJob).where(BackgroundJob.id == job_id))
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    await require_workspace_access(job.workspace_id, current_user, db)
    return job


@router.get("/workspace/{workspace_id}", response_model=list[BackgroundJobOut])
async def list_workspace_jobs(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BackgroundJob]:
    """List background jobs scoped to an authorized brand workspace."""
    await require_workspace_access(workspace_id, current_user, db)
    rows = (
        await db.execute(
            select(BackgroundJob)
            .where(BackgroundJob.workspace_id == workspace_id)
            .order_by(BackgroundJob.created_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.post("/worker/execute", response_model=BackgroundJobOut)
async def worker_execute_job(
    payload: WorkerExecuteJobRequest,
    request: Request,
    x_worker_secret: str | None = Header(default=None),
) -> BackgroundJob:
    """Internal Cloud Tasks / Worker execution endpoint protected by shared worker secret."""
    settings = get_settings()
    if not x_worker_secret or not hmac.compare_digest(
        x_worker_secret, settings.worker_shared_secret
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid worker token")

    session_factory = getattr(request.app.state, "session_factory", async_session_factory)
    boardroom_graph = getattr(request.app.state, "boardroom_graph", None)
    job = await execute_background_job(
        job_id=payload.job_id,
        workspace_id=payload.workspace_id,
        organization_id=payload.organization_id,
        session_factory=session_factory,
        boardroom_graph=boardroom_graph,
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job
