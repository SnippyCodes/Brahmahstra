"""Google Cloud Platform adapters: Cloud Storage (GCS) + Cloud Tasks with local fallbacks."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta
from pathlib import Path
from typing import Any

from brahmastra.core.config import get_settings

logger = logging.getLogger(__name__)


class GCSObjectStore:
    """Stores binary/document files in Google Cloud Storage or local fallback directory."""

    def __init__(self) -> None:
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            from google.cloud import storage

            self._client = storage.Client(project=get_settings().gcp_project_id or None)
        return self._client

    def put_bytes_sync(
        self,
        *,
        object_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict[str, str]:
        """Upload object bytes to GCS when GCS_BUCKET is configured, else local storage dir."""
        settings = get_settings()
        clean_path = object_path.lstrip("/")
        bucket_name = settings.gcs_bucket.strip()

        if bucket_name:
            client = self._get_client()
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(clean_path)
            blob.upload_from_string(data, content_type=content_type)
            return {
                "backend": "gcs",
                "uri": f"gs://{bucket_name}/{clean_path}",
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
        """Async wrapper around GCS/local object upload."""
        return await asyncio.to_thread(
            self.put_bytes_sync,
            object_path=object_path,
            data=data,
            content_type=content_type,
        )

    def read_bytes_sync(self, *, object_path: str) -> bytes:
        """Read stored bytes from GCS or local fallback directory."""
        settings = get_settings()
        clean_path = object_path.lstrip("/")
        bucket_name = settings.gcs_bucket.strip()

        if bucket_name:
            client = self._get_client()
            blob = client.bucket(bucket_name).blob(clean_path)
            return blob.download_as_bytes()

        target = Path(settings.local_storage_dir) / clean_path
        if not target.exists():
            raise FileNotFoundError(f"Stored object not found: {clean_path}")
        return target.read_bytes()

    async def read_bytes(self, *, object_path: str) -> bytes:
        """Async wrapper around GCS/local object read."""
        return await asyncio.to_thread(self.read_bytes_sync, object_path=object_path)

    def create_signed_url_sync(self, *, object_path: str, expires_seconds: int = 900) -> str | None:
        """Return short-lived V4 signed URL when running against GCS."""
        settings = get_settings()
        bucket_name = settings.gcs_bucket.strip()
        if not bucket_name:
            return None
        client = self._get_client()
        blob = client.bucket(bucket_name).blob(object_path.lstrip("/"))
        return blob.generate_signed_url(
            version="v4",
            expiration=timedelta(seconds=expires_seconds),
            method="GET",
        )


class CloudTasksDispatcher:
    """Dispatches async background jobs to Google Cloud Tasks HTTP targets."""

    def __init__(self) -> None:
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            from google.cloud import tasks_v2

            self._client = tasks_v2.CloudTasksClient()
        return self._client

    def enqueue_http_task_sync(
        self,
        *,
        job_id: str,
        organization_id: str,
        workspace_id: str,
        job_type: str,
    ) -> str | None:
        """Enqueue a Cloud Tasks HTTP POST to the separate Cloud Run Worker service."""
        settings = get_settings()
        if not (
            settings.gcp_project_id.strip()
            and settings.cloud_tasks_queue.strip()
            and settings.worker_service_url.strip()
        ):
            return None

        from google.cloud import tasks_v2

        client = self._get_client()
        parent = client.queue_path(
            settings.gcp_project_id.strip(),
            settings.gcp_location.strip(),
            settings.cloud_tasks_queue.strip(),
        )
        worker_url = settings.worker_service_url.rstrip("/") + "/api/v1/jobs/worker/execute"
        body = json.dumps(
            {
                "job_id": job_id,
                "organization_id": organization_id,
                "workspace_id": workspace_id,
                "job_type": job_type,
            }
        ).encode("utf-8")

        task = tasks_v2.Task(
            http_request=tasks_v2.HttpRequest(
                http_method=tasks_v2.HttpMethod.POST,
                url=worker_url,
                headers={
                    "Content-Type": "application/json",
                    "X-Worker-Secret": settings.worker_shared_secret,
                },
                body=body,
            )
        )
        created = client.create_task(request={"parent": parent, "task": task})
        return str(created.name)

    async def enqueue_http_task(
        self,
        *,
        job_id: str,
        organization_id: str,
        workspace_id: str,
        job_type: str,
    ) -> str | None:
        """Async wrapper around Cloud Tasks enqueue."""
        return await asyncio.to_thread(
            self.enqueue_http_task_sync,
            job_id=job_id,
            organization_id=organization_id,
            workspace_id=workspace_id,
            job_type=job_type,
        )


gcs_object_store = GCSObjectStore()
cloud_tasks_dispatcher = CloudTasksDispatcher()
