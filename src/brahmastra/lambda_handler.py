"""AWS Lambda entrypoint for FastAPI via Mangum + SQS background worker handler."""

import asyncio
import json
import logging
from typing import Any

from mangum import Mangum

from brahmastra.core.database import async_session_factory
from brahmastra.main import app
from brahmastra.services.boardroom import build_boardroom_graph
from brahmastra.services.jobs import execute_background_job

logger = logging.getLogger(__name__)

# Synchronous API Gateway HTTP API / Function URL adapter (runs lifespan on cold start)
api_handler = Mangum(app, lifespan="on")
_boardroom_graph: Any | None = None


def _get_boardroom_graph() -> Any:
    """Reuse app-state Boardroom graph when initialized, compiling lazily for SQS-only containers."""
    global _boardroom_graph
    graph = getattr(app.state, "boardroom_graph", None)
    if graph is not None:
        return graph
    if _boardroom_graph is None:
        _boardroom_graph = build_boardroom_graph()
    return _boardroom_graph


def _ensure_thread_event_loop() -> None:
    """Ensure MainThread has a current asyncio event loop (required for Mangum on Python 3.14+)."""
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())


async def _run_sqs_job(body: dict[str, Any]) -> None:
    await execute_background_job(
        job_id=str(body["job_id"]),
        workspace_id=str(body["workspace_id"]),
        organization_id=body.get("organization_id"),
        session_factory=async_session_factory,
        boardroom_graph=_get_boardroom_graph(),
    )


def handler(event: dict[str, Any], context: Any) -> Any:
    """Unified AWS Lambda handler supporting API Gateway HTTP events and SQS worker events."""
    if "Records" in event and event["Records"]:
        _ensure_thread_event_loop()
        loop = asyncio.get_event_loop()
        batch_failures: list[dict[str, str]] = []
        for record in event["Records"]:
            msg_id = record.get("messageId", "unknown")
            try:
                body = json.loads(record.get("body", "{}"))
                if body.get("job_id") and body.get("workspace_id"):
                    loop.run_until_complete(_run_sqs_job(body))
                logger.info(
                    "Processed SQS job_type=%s workspace_id=%s job_id=%s msg_id=%s",
                    body.get("job_type"),
                    body.get("workspace_id"),
                    body.get("job_id"),
                    msg_id,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Failed processing SQS record %s: %s", msg_id, exc)
                batch_failures.append({"itemIdentifier": msg_id})
        return {"batchItemFailures": batch_failures}

    _ensure_thread_event_loop()
    return api_handler(event, context)
