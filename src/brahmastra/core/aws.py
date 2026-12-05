"""AWS boto3 service adapters: Amazon Bedrock Converse API, S3 artifact store, and SQS queue."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from brahmastra.core.config import get_settings

logger = logging.getLogger(__name__)


class BedrockConverseAdapter:
    """Thread-safe singleton wrapper around boto3 bedrock-runtime Converse API."""

    def __init__(self) -> None:
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            settings = get_settings()
            cfg = Config(
                retries={"max_attempts": 5, "mode": "adaptive"},
                connect_timeout=5,
                read_timeout=int(settings.llm_timeout_seconds),
                max_pool_connections=50,
            )
            self._client = boto3.client(
                "bedrock-runtime",
                region_name=settings.aws_region,
                config=cfg,
            )
        return self._client

    def converse_sync(
        self,
        *,
        model_id: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float = 0.3,
    ) -> dict[str, Any]:
        """Call Amazon Bedrock Converse API with explicit maxTokens and adaptive retry."""
        system_prompts: list[dict[str, str]] = []
        converse_messages: list[dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role", "user")
            text = (msg.get("content") or "").strip()
            if not text:
                continue
            if role == "system":
                system_prompts.append({"text": text})
            else:
                mapped_role = "assistant" if role == "assistant" else "user"
                converse_messages.append({"role": mapped_role, "content": [{"text": text}]})

        if not converse_messages:
            converse_messages = [{"role": "user", "content": [{"text": "Proceed."}]}]

        client = self._get_client()
        kwargs: dict[str, Any] = {
            "modelId": model_id,
            "messages": converse_messages,
            "inferenceConfig": {
                "maxTokens": max(64, int(max_tokens)),
                "temperature": float(temperature),
            },
        }
        if system_prompts:
            kwargs["system"] = system_prompts

        try:
            response = client.converse(**kwargs)
        except ClientError as exc:
            logger.warning("Bedrock Converse API error for model %s: %s", model_id, exc)
            raise

        content_blocks = response.get("output", {}).get("message", {}).get("content", [])
        text_parts = [block["text"] for block in content_blocks if "text" in block]
        usage = response.get("usage", {})
        return {
            "text": "\n".join(text_parts),
            "input_tokens": int(usage.get("inputTokens", 0) or 0),
            "output_tokens": int(usage.get("outputTokens", 0) or 0),
        }

    async def converse(
        self,
        *,
        model_id: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float = 0.3,
    ) -> dict[str, Any]:
        """Run synchronous boto3 Converse API in a worker thread without blocking FastAPI."""
        return await asyncio.to_thread(
            self.converse_sync,
            model_id=model_id,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )


class S3ArtifactStore:
    """S3 artifact archiver and presigned URL generator for crawled snapshots and briefs."""

    def __init__(self) -> None:
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            settings = get_settings()
            cfg = Config(
                retries={"total_max_attempts": 3, "mode": "adaptive"},
                connect_timeout=5,
                read_timeout=15,
                max_pool_connections=50,
            )
            self._client = boto3.client("s3", region_name=settings.aws_region, config=cfg)
        return self._client

    def put_json_sync(self, *, key: str, payload: Any) -> str | None:
        """Archive a JSON artifact to S3 when AWS_S3_BUCKET is configured."""
        settings = get_settings()
        bucket = settings.aws_s3_bucket.strip()
        if not bucket:
            return None
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        client = self._get_client()
        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=body,
            ContentType="application/json; charset=utf-8",
            ServerSideEncryption="AES256",
        )
        return f"s3://{bucket}/{key}"

    async def put_json(self, *, key: str, payload: Any) -> str | None:
        """Async wrapper around S3 put_object."""
        return await asyncio.to_thread(self.put_json_sync, key=key, payload=payload)

    def put_bytes_sync(
        self,
        *,
        object_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict[str, str]:
        """Upload raw object bytes to S3 when AWS_S3_BUCKET is set, else local storage dir."""
        settings = get_settings()
        clean_path = object_path.lstrip("/")
        bucket = settings.aws_s3_bucket.strip()

        if bucket:
            client = self._get_client()
            client.put_object(
                Bucket=bucket,
                Key=clean_path,
                Body=data,
                ContentType=content_type,
                ServerSideEncryption="AES256",
            )
            return {
                "backend": "s3",
                "uri": f"s3://{bucket}/{clean_path}",
                "object_path": clean_path,
            }

        target = Path(settings.local_storage_dir) / clean_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return {
            "backend": "local",
            "uri": f"file://{target.as_posix()}",
            "object_path": clean_path,
        }

    async def put_bytes(
        self,
        *,
        object_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict[str, str]:
        """Async wrapper around S3/local object upload."""
        return await asyncio.to_thread(
            self.put_bytes_sync,
            object_path=object_path,
            data=data,
            content_type=content_type,
        )

    def read_bytes_sync(self, *, object_path: str) -> bytes:
        """Read stored object bytes from S3 or local storage fallback directory."""
        settings = get_settings()
        clean_path = object_path.lstrip("/")
        bucket = settings.aws_s3_bucket.strip()

        if bucket:
            client = self._get_client()
            resp = client.get_object(Bucket=bucket, Key=clean_path)
            return resp["Body"].read()

        target = Path(settings.local_storage_dir) / clean_path
        if not target.exists():
            raise FileNotFoundError(f"Stored object not found: {clean_path}")
        return target.read_bytes()

    async def read_bytes(self, *, object_path: str) -> bytes:
        """Async wrapper around S3/local object read."""
        return await asyncio.to_thread(self.read_bytes_sync, object_path=object_path)

    def create_presigned_download_url(self, *, key: str, expires_in: int = 3600) -> str | None:
        """Generate a short-lived presigned GET URL for an S3 artifact."""
        settings = get_settings()
        bucket = settings.aws_s3_bucket.strip()
        if not bucket:
            return None
        client = self._get_client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expires_in,
        )


class SQSJobDispatcher:
    """Optional SQS dispatcher for async heavy background jobs on AWS."""

    def __init__(self) -> None:
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            settings = get_settings()
            cfg = Config(
                retries={"total_max_attempts": 3, "mode": "adaptive"},
                connect_timeout=5,
                read_timeout=10,
            )
            self._client = boto3.client("sqs", region_name=settings.aws_region, config=cfg)
        return self._client

    def enqueue_sync(
        self,
        *,
        job_type: str,
        workspace_id: str,
        payload: dict[str, Any],
        job_id: str | None = None,
        organization_id: str | None = None,
    ) -> str | None:
        """Send an asynchronous workflow job to SQS if AWS_SQS_QUEUE_URL is configured."""
        settings = get_settings()
        queue_url = settings.aws_sqs_queue_url.strip()
        if not queue_url:
            return None
        message_body: dict[str, Any] = {
            "job_type": job_type,
            "workspace_id": workspace_id,
            "payload": payload,
        }
        if job_id:
            message_body["job_id"] = job_id
        if organization_id:
            message_body["organization_id"] = organization_id

        client = self._get_client()
        resp = client.send_message(
            QueueUrl=queue_url,
            MessageBody=json.dumps(message_body),
            MessageAttributes={
                "job_type": {"DataType": "String", "StringValue": job_type},
                "workspace_id": {"DataType": "String", "StringValue": workspace_id},
            },
        )
        return str(resp.get("MessageId", ""))

    async def enqueue(
        self,
        *,
        job_type: str,
        workspace_id: str,
        payload: dict[str, Any],
        job_id: str | None = None,
        organization_id: str | None = None,
    ) -> str | None:
        """Async wrapper around SQS send_message."""
        return await asyncio.to_thread(
            self.enqueue_sync,
            job_type=job_type,
            workspace_id=workspace_id,
            payload=payload,
            job_id=job_id,
            organization_id=organization_id,
        )


bedrock_adapter = BedrockConverseAdapter()
s3_artifact_store = S3ArtifactStore()
sqs_dispatcher = SQSJobDispatcher()
