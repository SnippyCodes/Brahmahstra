"""Tests for GCP architecture layers: Org multi-tenancy, GCS/local files, chunks, Reviewer Agent, Worker & Rate Limiter."""

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from brahmastra.core.config import get_settings
from brahmastra.worker import create_worker_app
from tests.conftest import open_test_client


async def _register(client: AsyncClient, email: str, name: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_org_tenancy_gcs_upload_reviewer_and_async_worker(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_DIR", (tmp_path / "gcs_local").as_posix())
    get_settings.cache_clear()

    async with open_test_client(tmp_path, name="test_gcp.db") as client:
        headers_owner = await _register(client, "agency@brahmastra.ai", "Agency Owner")
        headers_admin = await _register(client, "lead@brahmastra.ai", "Agency Admin")
        headers_outsider = await _register(client, "outsider@other.ai", "Outsider")

        # 1. Organization creation & agency admin invite
        org_resp = await client.post(
            "/api/v1/organizations",
            headers=headers_owner,
            json={"name": "Apex Growth Agency", "plan_tier": "agency"},
        )
        assert org_resp.status_code == 201
        org_id = org_resp.json()["id"]

        invite_org = await client.post(
            f"/api/v1/organizations/{org_id}/invite",
            headers=headers_owner,
            json={"email": "lead@brahmastra.ai", "role": "admin"},
        )
        assert invite_org.status_code == 201

        # Outsider attempting to create brand under Apex org MUST receive 403
        spoof_ws = await client.post(
            "/api/v1/workspaces",
            headers=headers_outsider,
            json={"name": "Spoofed Brand", "organization_id": org_id},
        )
        assert spoof_ws.status_code == 403

        # Owner creates brand under Apex org; org admin gets delegated access
        ws_resp = await client.post(
            "/api/v1/workspaces",
            headers=headers_owner,
            json={
                "name": "Client Brand Alpha",
                "organization_id": org_id,
                "industry": "Consumer Electronics",
                "target_geography": "Mumbai & Delhi",
                "monthly_budget_inr": 150000,
            },
        )
        assert ws_resp.status_code == 201
        ws_id = ws_resp.json()["id"]
        assert ws_resp.json()["organization_id"] == org_id

        admin_brands = await client.get(
            f"/api/v1/organizations/{org_id}/brands", headers=headers_admin
        )
        assert admin_brands.status_code == 200
        assert len(admin_brands.json()) == 1

        # 2. Upload file to GCS/local storage -> FileObject + chunked KnowledgeChunk vector search
        upload_resp = await client.post(
            "/api/v1/knowledge/upload-file",
            headers=headers_owner,
            data={"workspace_id": ws_id},
            files={
                "file": (
                    "brand_positioning.md",
                    b"Client Brand Alpha builds modular noise-canceling headphones tailored for commuters in Mumbai and Delhi.",
                    "text/markdown",
                )
            },
        )
        assert upload_resp.status_code == 201
        file_data = upload_resp.json()
        assert file_data["storage_backend"] == "local"
        assert file_data["organization_id"] == org_id

        search_resp = await client.get(
            f"/api/v1/knowledge/search/{ws_id}",
            headers=headers_owner,
            params={"q": "modular noise-canceling headphones Mumbai"},
        )
        assert search_resp.status_code == 200
        assert len(search_resp.json()["citations"]) >= 1

        # 3. Boardroom workflow includes dedicated Reviewer Agent validation gate
        camp_resp = await client.post(
            "/api/v1/workflows/boardroom/run",
            headers=headers_owner,
            json={
                "workspace_id": ws_id,
                "title": "Metro Commuter Launch",
                "objective": "Drive 500 headphone pre-orders in Mumbai & Delhi",
                "budget_inr": 150000,
                "use_boardroom": True,
            },
        )
        assert camp_resp.status_code == 201
        reviewer = camp_resp.json()["strategy_json"]["reviewer_validation"]
        assert reviewer["reviewer_role"] == "Reviewer Agent"
        assert reviewer["passed"] is True
        assert reviewer["verified_evidence_count"] >= 1

        # 4. Async BackgroundJob enqueue + idempotency + outsider 403
        job_resp = await client.post(
            "/api/v1/jobs/enqueue",
            headers=headers_owner,
            json={
                "workspace_id": ws_id,
                "job_type": "market_research",
                "idempotency_key": "mr-metro-1",
                "payload": {"topic": "Commuter ANC headphones India"},
            },
        )
        assert job_resp.status_code == 202
        job_id = job_resp.json()["id"]

        # Duplicate idempotency key returns existing job
        dup_resp = await client.post(
            "/api/v1/jobs/enqueue",
            headers=headers_owner,
            json={
                "workspace_id": ws_id,
                "job_type": "market_research",
                "idempotency_key": "mr-metro-1",
                "payload": {"topic": "Commuter ANC headphones India"},
            },
        )
        assert dup_resp.json()["id"] == job_id

        # Outsider cannot poll job
        assert (await client.get(f"/api/v1/jobs/{job_id}", headers=headers_outsider)).status_code == 403

        polled = await client.get(f"/api/v1/jobs/{job_id}", headers=headers_owner)
        assert polled.status_code == 200
        assert polled.json()["status"] == "completed"
        assert "report_id" in polled.json()["result_json"]

        # 5. Rate-limit header & payload-size guardrail (413)
        assert "x-ratelimit-remaining" in polled.headers
        oversized = await client.post(
            "/api/v1/knowledge/ingest-text",
            headers={**headers_owner, "Content-Length": str(20 * 1024 * 1024)},
            json={"workspace_id": ws_id, "title": "x", "content": "oversized test"},
        )
        assert oversized.status_code == 413

    # 6. Standalone Cloud Run Worker app executes Cloud Tasks HTTP push cleanly
    db_file = tmp_path / "test_gcp.db"
    worker_app = create_worker_app(database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
    async with worker_app.router.lifespan_context(worker_app), AsyncClient(
        transport=ASGITransport(app=worker_app), base_url="http://127.0.0.1:8081"
    ) as w_client:
        w_health = await w_client.get("/health")
        assert w_health.status_code == 200
        assert w_health.json()["service"] == "brahmastra-worker"

        # Reject missing/bad worker secret
        unauth = await w_client.post(
            "/api/v1/jobs/worker/execute",
            json={"job_id": job_id, "workspace_id": ws_id, "job_type": "market_research"},
        )
        assert unauth.status_code == 401

        auth_exec = await w_client.post(
            "/api/v1/jobs/worker/execute",
            headers={"X-Worker-Secret": get_settings().worker_shared_secret},
            json={
                "job_id": job_id,
                "organization_id": org_id,
                "workspace_id": ws_id,
                "job_type": "market_research",
            },
        )
        assert auth_exec.status_code == 200
        assert auth_exec.json()["status"] == "completed"

    get_settings.cache_clear()
