"""Tests for AWS cloud architecture: Org RBAC, S3/local files, chunks, Reviewer Agent, SQS jobs & hardening."""

import asyncio
import os
from pathlib import Path

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import select

from brahmastra.core.config import Settings, get_settings
from brahmastra.core.database import create_engine_and_sessionmaker, init_db
from brahmastra.core.security import RateLimitAndPayloadMiddleware, create_access_token
from brahmastra.models.entities import KnowledgeChunk, User, Workspace
from brahmastra.services.credits import charge_workspace_credits
from brahmastra.services.knowledge_brain import ingest_text_source
from tests.conftest import open_test_client


async def _register(client: AsyncClient, email: str, name: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_org_tenancy_s3_upload_reviewer_and_async_jobs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_DIR", (tmp_path / "s3_local").as_posix())
    get_settings.cache_clear()

    async with open_test_client(tmp_path, name="test_aws_arch.db") as client:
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

        # 2. Upload file via S3/local store -> FileObject + chunked KnowledgeChunk retrieval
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

    get_settings.cache_clear()


async def test_security_and_scale_hardening(tmp_path: Path) -> None:
    # 1. Production validator rejects default AUTH_SECRET
    with pytest.raises(ValueError, match="AUTH_SECRET"):
        Settings(environment="production")
    prod_settings = Settings(environment="production", auth_secret="a" * 40)
    assert prod_settings.environment == "production"

    # 2. Rate limiter keys by authenticated user ID and X-Forwarded-For
    token = create_access_token(user_id="user-123", email="u@test.com")
    key_user = RateLimitAndPayloadMiddleware._resolve_rate_limit_key(
        {"client": ("10.0.0.1", 1234)},
        {b"authorization": f"Bearer {token}".encode("ascii"), b"x-forwarded-for": b"203.0.113.9"},
    )
    assert key_user == "user:user-123"
    key_xff = RateLimitAndPayloadMiddleware._resolve_rate_limit_key(
        {"client": ("10.0.0.1", 1234)},
        {b"x-forwarded-for": b"10.0.0.1, 203.0.113.9"},
    )
    assert key_xff == "ip:203.0.113.9"

    # 3. Atomic credit deduction prevents negative balance under concurrent requests & saves embedding_vec
    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'atomic_credits.db').as_posix()}"
    engine, session_factory = create_engine_and_sessionmaker(database_url=db_url)
    await init_db(engine)
    async with session_factory() as db:
        u = User(email="c@test.com", full_name="Credit Tester", hashed_password="h")
        db.add(u)
        await db.flush()
        ws = Workspace(name="Atomic WS", slug="atomic-ws", owner_id=u.id, credit_balance=20)
        db.add(ws)
        await db.flush()
        await ingest_text_source(
            db, workspace_id=ws.id, title="Vec Doc", content="pgvector embedding verification chunk"
        )
        chunk = (
            await db.execute(select(KnowledgeChunk).where(KnowledgeChunk.workspace_id == ws.id))
        ).scalar_one()
        assert chunk.embedding_vec and len(chunk.embedding_vec) == 64
        ws_id, u_id = ws.id, u.id
        await db.commit()

    async def _try_charge() -> bool:
        async with session_factory() as sess:
            w = (await sess.execute(select(Workspace).where(Workspace.id == ws_id))).scalar_one()
            try:
                await charge_workspace_credits(
                    sess, workspace=w, user_id=u_id, action_type="boardroom_campaign", credits=15
                )
                await sess.commit()
                return True
            except HTTPException:
                await sess.rollback()
                return False

    results = await asyncio.gather(_try_charge(), _try_charge())
    assert results.count(True) == 1
    assert results.count(False) == 1
    async with session_factory() as sess:
        final_ws = (await sess.execute(select(Workspace).where(Workspace.id == ws_id))).scalar_one()
        assert final_ws.credit_balance == 5
    await engine.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_POSTGRES_URL"),
    reason="Set TEST_POSTGRES_URL to a NOBYPASSRLS Postgres URL to verify RLS end-to-end",
)
async def test_postgres_rls_single_id_routes_mcp_and_sqs_worker() -> None:
    """Verify single-ID routes, MCP tools, and SQS worker under live PostgreSQL FORCE RLS."""
    pg_url = os.environ["TEST_POSTGRES_URL"]
    from httpx import ASGITransport

    from brahmastra.main import create_app
    from brahmastra.services.jobs import execute_background_job

    app = create_app(database_url=pg_url)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            import uuid

            suffix = uuid.uuid4().hex[:8]
            owner_h = await _register(client, f"pg_owner_{suffix}@test.ai", "PG Owner")
            other_h = await _register(client, f"pg_other_{suffix}@test.ai", "PG Other")

            ws_res = await client.post(
                "/api/v1/workspaces",
                headers=owner_h,
                json={"name": f"PG Brand {suffix}"},
            )
            assert ws_res.status_code == 201
            ws_id = ws_res.json()["id"]
            org_id = ws_res.json()["organization_id"]

            # 1. Single-ID Campaign, ActionQueueItem, ChatSession, VideoConcept, BackgroundJob
            camp = (
                await client.post(
                    "/api/v1/workflows/boardroom/run",
                    headers=owner_h,
                    json={
                        "workspace_id": ws_id,
                        "title": "PG RLS Test",
                        "objective": "Verify RLS single-ID lookup works for owner",
                        "use_boardroom": False,
                    },
                )
            ).json()
            assert (await client.get(f"/api/v1/workflows/campaign/{camp['id']}", headers=owner_h)).status_code == 200
            assert (await client.get(f"/api/v1/workflows/campaign/{camp['id']}", headers=other_h)).status_code == 404

            q_items = (await client.get(f"/api/v1/approvals/queue/{ws_id}", headers=owner_h)).json()
            assert len(q_items) >= 1
            item_id = q_items[0]["id"]
            assert (
                await client.post(
                    f"/api/v1/approvals/queue/{item_id}/approve",
                    headers=owner_h,
                    json={"note": "ok"},
                )
            ).status_code == 200
            assert (
                await client.post(
                    f"/api/v1/approvals/queue/{item_id}/approve",
                    headers=other_h,
                    json={"note": "hack"},
                )
            ).status_code == 404

            sess = (
                await client.post(
                    "/api/v1/chat/sessions",
                    headers=owner_h,
                    json={"workspace_id": ws_id, "mode": "video_research", "title": "PG Chat"},
                )
            ).json()
            assert (
                await client.post(
                    f"/api/v1/chat/sessions/{sess['id']}/messages",
                    headers=owner_h,
                    json={"message": "Short hook test", "run_youtube_lookup": False},
                )
            ).status_code == 200

            # 2. MCP tool call with RLS
            mcp_res = await client.post(
                "/mcp/",
                headers={**owner_h, "Accept": "application/json, text/event-stream"},
                json={
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "get_workspace_brand_context",
                        "arguments": {"workspace_id": ws_id},
                    },
                },
            )
            assert mcp_res.status_code == 200
            assert '"isError":false' in mcp_res.text.replace(" ", "") or '"isError":true' not in mcp_res.text.replace(" ", "")

            # 3. BackgroundJob enqueue + SQS worker execution under Postgres RLS
            job_res = await client.post(
                "/api/v1/jobs/enqueue",
                headers=owner_h,
                json={"workspace_id": ws_id, "job_type": "market_research", "payload": {"topic": "pg rls"}},
            )
            assert job_res.status_code == 202
            job_id = job_res.json()["id"]
            assert (await client.get(f"/api/v1/jobs/{job_id}", headers=owner_h)).status_code == 200

            executed = await execute_background_job(
                job_id=job_id,
                workspace_id=ws_id,
                organization_id=org_id,
                session_factory=app.state.session_factory,
            )
            assert executed is not None and executed.status == "completed"
