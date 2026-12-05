"""AWS Lambda entrypoint for FastAPI via Mangum + optional SQS background worker handler."""

import asyncio
import json
import logging
from typing import Any

from mangum import Mangum

from brahmastra.main import app

logger = logging.getLogger(__name__)

# Synchronous API Gateway HTTP API / Function URL adapter (runs lifespan on cold start)
api_handler = Mangum(app, lifespan="on")


def _ensure_thread_event_loop() -> None:
    """Ensure MainThread has a current asyncio event loop (required for Mangum on Python 3.14+)."""
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())


def handler(event: dict[str, Any], context: Any) -> Any:
    """Unified AWS Lambda handler supporting API Gateway HTTP events and SQS worker events."""
    if "Records" in event and event["Records"]:
        batch_failures: list[dict[str, str]] = []
        for record in event["Records"]:
            msg_id = record.get("messageId", "unknown")
            try:
                body = json.loads(record.get("body", "{}"))
                logger.info(
                    "Processed SQS job_type=%s workspace_id=%s msg_id=%s",
                    body.get("job_type"),
                    body.get("workspace_id"),
                    msg_id,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Failed processing SQS record %s: %s", msg_id, exc)
                batch_failures.append({"itemIdentifier": msg_id})
        return {"batchItemFailures": batch_failures}

    _ensure_thread_event_loop()
    return api_handler(event, context)
