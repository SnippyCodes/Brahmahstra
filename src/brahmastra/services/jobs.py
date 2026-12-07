"""Asynchronous background job service & tenant-verified worker executor (AWS SQS / Local)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from brahmastra.core.aws import sqs_dispatcher
from brahmastra.core.database import async_session_factory, set_rls_org_context
from brahmastra.models.entities import (
    ActionQueueItem,
    BackgroundJob,
    Campaign,
    OrganizationMembership,
    Workspace,
    WorkspaceMember,
)
from brahmastra.services.boardroom import (
    build_boardroom_graph,
    build_boardroom_state,
    run_boardroom_workflow,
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
from brahmastra.services.knowledge_brain import ingest_url_source
from brahmastra.services.market_research import run_live_market_research
from brahmastra.services.onboarding import onboard_workspace_from_website


async def enqueue_background_job(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    job_type: str,
    payload: dict[str, Any],
    idempotency_key: str | None = None,
) -> tuple[BackgroundJob, bool]:
    """Create a BackgroundJob (idempotent) and dispatch to AWS SQS when configured."""
    if idempotency_key:
        existing = (
            await db.execute(
                select(BackgroundJob).where(
                    BackgroundJob.workspace_id == workspace.id,
                    BackgroundJob.idempotency_key == idempotency_key,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False

    job_kwargs: dict[str, Any] = {
        "organization_id": workspace.organization_id,
        "workspace_id": workspace.id,
        "created_by": user_id,
        "job_type": job_type,
        "status": "queued",
        "payload_json": payload,
    }
    if idempotency_key:
        job_kwargs["idempotency_key"] = idempotency_key

    job = BackgroundJob(**job_kwargs)
    db.add(job)
    await db.flush()

    sqs_message_id = await sqs_dispatcher.enqueue(
        job_id=job.id,
        organization_id=workspace.organization_id,
        workspace_id=workspace.id,
        job_type=job_type,
        payload=payload,
    )
    if sqs_message_id:
        job.result_json = {"sqs_message_id": sqs_message_id}

    await record_audit_event(
        db,
        workspace_id=workspace.id,
        actor_id=user_id,
        event_type="background_job_enqueued",
        resource_type="background_job",
        resource_id=job.id,
        details={"job_type": job_type, "sqs": bool(sqs_message_id)},
    )
    await db.flush()
    return job, bool(not sqs_message_id)


async def _verify_worker_tenant_scope(
    db: AsyncSession,
    *,
    job: BackgroundJob,
    expected_workspace_id: str,
    expected_organization_id: str | None,
) -> Workspace:
    """Re-check organization and brand workspace membership inside the worker before executing."""
    if job.workspace_id != expected_workspace_id:
        raise PermissionError("Worker workspace mismatch")
    if expected_organization_id and job.organization_id != expected_organization_id:
        raise PermissionError("Worker organization mismatch")

    ws = (
        await db.execute(select(Workspace).where(Workspace.id == job.workspace_id))
    ).scalar_one_or_none()
    if ws is None:
        raise PermissionError("Target workspace no longer exists")
    await set_rls_org_context(db, expected_organization_id or ws.organization_id)

    if job.created_by:
        ws_mem = (
            await db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == ws.id,
                    WorkspaceMember.user_id == job.created_by,
                )
            )
        ).scalar_one_or_none()
        org_mem = None
        if ws.organization_id:
            org_mem = (
                await db.execute(
                    select(OrganizationMembership).where(
                        OrganizationMembership.organization_id == ws.organization_id,
                        OrganizationMembership.user_id == job.created_by,
                    )
                )
            ).scalar_one_or_none()
        if ws_mem is None and org_mem is None:
            raise PermissionError("Job creator no longer holds workspace or organization access")

    return ws


def _is_permanent_job_error(exc: Exception) -> bool:
    """Return True for non-retryable client/tenant errors so SQS does not retry them."""
    if isinstance(exc, (PermissionError, ValueError, KeyError)):
        return True
    return isinstance(exc, HTTPException) and 400 <= exc.status_code < 500


async def execute_background_job(
    *,
    job_id: str,
    workspace_id: str,
    organization_id: str | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    boardroom_graph: Any | None = None,
) -> BackgroundJob | None:
    """Execute a queued job inside an isolated DB session with strict tenant re-verification."""
    factory = session_factory or async_session_factory
    async with factory() as db:
        await set_rls_org_context(db, organization_id)
        job = (
            await db.execute(select(BackgroundJob).where(BackgroundJob.id == job_id))
        ).scalar_one_or_none()
        if job is None:
            return None
        if job.status in {"completed", "failed"}:
            return job

        job.attempts += 1
        job.status = "running"
        job.started_at = datetime.now(UTC)
        await db.commit()

        try:
            ws = await _verify_worker_tenant_scope(
                db,
                job=job,
                expected_workspace_id=workspace_id,
                expected_organization_id=organization_id,
            )
            payload = job.payload_json or {}
            result: dict[str, Any] = {}

            if job.job_type == "ingest_url":
                src, created = await ingest_url_source(
                    db,
                    workspace_id=ws.id,
                    url=str(payload["url"]),
                    source_type=str(payload.get("source_type", "webpage")),
                )
                result = {"source_id": src.id, "title": src.title, "created": created}

            elif job.job_type == "onboard_url":
                ensure_sufficient_credits(ws, "website_refresh")
                onboard_res = await onboard_workspace_from_website(
                    db,
                    workspace=ws,
                    website_url=str(payload["website_url"]),
                )
                await charge_workspace_credits(
                    db,
                    workspace=ws,
                    user_id=job.created_by,
                    action_type="website_refresh",
                    cost_usd=onboard_res["cost_usd"],
                    model_used=onboard_res["model_used"],
                    latency_ms=onboard_res["latency_ms"],
                )
                result = {
                    "audit_id": onboard_res["audit_id"],
                    "ingested_urls": onboard_res["ingested_urls"],
                }

            elif job.job_type == "creative_adapt":
                ensure_sufficient_credits(ws, "creative_studio")
                adapted_assets = await adapt_concept_across_formats(
                    db,
                    workspace=ws,
                    source_asset_id=payload.get("source_asset_id"),
                    title=str(payload.get("title") or "Adapted Omnichannel Concept"),
                    campaign_concept=str(payload.get("campaign_concept") or ws.industry),
                    target_formats=list(payload.get("target_formats") or ["social_post"]),
                )
                await charge_workspace_credits(
                    db,
                    workspace=ws,
                    user_id=job.created_by,
                    action_type="creative_studio",
                    cost_usd=sum(a.cost_usd for a in adapted_assets),
                    model_used=adapted_assets[0].model_used if adapted_assets else "system",
                )
                result = {"asset_ids": [a.id for a in adapted_assets]}

            elif job.job_type == "market_research":
                ensure_sufficient_credits(ws, "market_research")
                report = await run_live_market_research(
                    db,
                    workspace=ws,
                    user_id=job.created_by,
                    topic=str(payload.get("topic") or ws.industry),
                    competitor_urls=list(payload.get("competitor_urls") or []),
                )
                await charge_workspace_credits(
                    db,
                    workspace=ws,
                    user_id=job.created_by,
                    action_type="market_research",
                    cost_usd=report.cost_usd,
                    model_used=report.model_used,
                    latency_ms=report.latency_ms,
                )
                result = {"report_id": report.id, "confidence": report.overall_confidence}

            elif job.job_type == "creative_kit":
                ensure_sufficient_credits(ws, "creative_studio")
                asset = await generate_creative_kit(
                    db,
                    workspace=ws,
                    campaign_id=payload.get("campaign_id"),
                    title=str(payload.get("title") or f"{ws.name} Campaign Kit"),
                    campaign_concept=str(payload.get("campaign_concept") or ws.industry),
                    target_audience=str(payload.get("target_audience") or ws.brand_audience),
                    key_message=str(payload.get("key_message") or ""),
                )
                await charge_workspace_credits(
                    db,
                    workspace=ws,
                    user_id=job.created_by,
                    action_type="creative_studio",
                    cost_usd=asset.cost_usd,
                    model_used=asset.model_used,
                )
                result = {"asset_id": asset.id, "title": asset.title}

            elif job.job_type == "boardroom_campaign":
                ensure_sufficient_credits(ws, "boardroom_campaign")
                graph = boardroom_graph or build_boardroom_graph()
                objective = str(payload.get("objective") or "Grow qualified audience & conversions")
                initial_state = await build_boardroom_state(
                    db,
                    workspace=ws,
                    objective=objective,
                    target_audience=str(payload.get("target_audience") or ""),
                    budget_inr=float(payload.get("budget_inr") or 0.0),
                    constraints=list(payload.get("constraints") or []),
                    use_boardroom=bool(payload.get("use_boardroom", True)),
                )
                citations = initial_state.get("citations", [])
                out = await run_boardroom_workflow(graph, initial_state)
                campaign = Campaign(
                    workspace_id=ws.id,
                    created_by=job.created_by,
                    title=str(payload.get("title") or "Async Boardroom Campaign"),
                    objective=initial_state["objective"],
                    target_audience=initial_state["target_audience"],
                    budget_inr=initial_state["budget_inr"],
                    status="awaiting_approval",
                    workflow_stage="coordinate",
                    boardroom_used=bool(payload.get("use_boardroom", True)),
                    strategy_json={
                        "context_profile": out.get("context_profile", {}),
                        "research_findings": out.get("research_findings", []),
                        "boardroom_deliberation": out.get("boardroom_deliberation", {}),
                        "reviewer_validation": out.get("reviewer_validation", {}),
                    },
                    channel_mix_json=out.get("channel_plan", {}),
                    briefs_json=out.get("creative_briefs", []),
                    epistemic_summary_json=out.get("epistemic_summary", {}),
                    total_cost_usd=float(out.get("total_cost_usd") or 0.0),
                    total_latency_ms=float(out.get("total_latency_ms") or 0.0),
                )
                db.add(campaign)
                await db.flush()
                for q_item in out.get("proposed_queue_items", []):
                    db.add(
                        ActionQueueItem(
                            workspace_id=ws.id,
                            campaign_id=campaign.id,
                            agent_name=q_item["agent_name"],
                            item_type=q_item["item_type"],
                            channel_category=q_item["channel_category"],
                            platform=q_item["platform"],
                            title=q_item["title"],
                            payload_json=q_item["payload"],
                            evidence_label=q_item["evidence_label"],
                            sources_json=citations[:3],
                            approval_status="pending_review",
                        )
                    )
                await charge_workspace_credits(
                    db,
                    workspace=ws,
                    user_id=job.created_by,
                    action_type="boardroom_campaign",
                    cost_usd=campaign.total_cost_usd,
                    model_used=",".join(out.get("models_used") or ["local"]),
                    latency_ms=campaign.total_latency_ms,
                )
                result = {"campaign_id": campaign.id, "title": campaign.title}

            job.status = "completed"
            job.result_json = {**(job.result_json or {}), **result}
            job.completed_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(job)
            return job

        except Exception as exc:  # noqa: BLE001
            await db.rollback()
            failed_job = (
                await db.execute(select(BackgroundJob).where(BackgroundJob.id == job_id))
            ).scalar_one_or_none()
            can_retry = (
                not _is_permanent_job_error(exc)
                and failed_job is not None
                and failed_job.attempts < failed_job.max_attempts
            )
            if failed_job is not None:
                failed_job.error_message = str(exc)
                if can_retry:
                    failed_job.status = "retrying"
                else:
                    failed_job.status = "failed"
                    failed_job.completed_at = datetime.now(UTC)
                await db.commit()
                await db.refresh(failed_job)
            if can_retry:
                # Re-raise transient errors so SQS Lambda reports batchItemFailures and retries/DLQs.
                raise
            return failed_job
