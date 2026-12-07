"""Unit tests for AWS boto3 Bedrock Converse, S3 artifact store, SQS dispatcher, and Lambda handler."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from mangum import Mangum

from brahmastra.core.aws import BedrockConverseAdapter, S3ArtifactStore, SQSJobDispatcher
from brahmastra.core.config import Settings
from brahmastra.core.llm import ModelRouter, ModelTier
from brahmastra.lambda_handler import handler
from brahmastra.main import create_app


async def test_bedrock_converse_sets_explicit_max_tokens_and_maps_system() -> None:
    mock_client = MagicMock()
    mock_client.converse.return_value = {
        "output": {"message": {"content": [{"text": '{"ok": true}'}]}},
        "usage": {"inputTokens": 120, "outputTokens": 45},
    }

    adapter = BedrockConverseAdapter()
    adapter._client = mock_client

    result = await adapter.converse(
        model_id="apac.anthropic.claude-sonnet-4-20250514-v1:0",
        messages=[
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "Evaluate this campaign."},
        ],
        max_tokens=1024,
        temperature=0.2,
    )

    assert result["text"] == '{"ok": true}'
    assert result["input_tokens"] == 120
    assert result["output_tokens"] == 45
    call_kwargs = mock_client.converse.call_args.kwargs
    assert call_kwargs["inferenceConfig"]["maxTokens"] == 1024
    assert call_kwargs["system"] == [{"text": "Be concise."}]
    assert call_kwargs["messages"] == [{"role": "user", "content": [{"text": "Evaluate this campaign."}]}]


async def test_model_router_uses_bedrock_adapter_when_enabled() -> None:
    router = ModelRouter()
    router.settings = Settings(use_aws_bedrock=True, bedrock_max_tokens=1500)

    with patch(
        "brahmastra.core.llm.bedrock_adapter.converse",
        return_value={"text": "Bedrock reply", "input_tokens": 100, "output_tokens": 50},
    ) as mock_converse:
        resp = await router.complete(
            messages=[{"role": "user", "content": "Draft launch plan"}],
            tier=ModelTier.REASONING,
            max_tokens=3000,
        )

    assert resp.content == "Bedrock reply"
    assert resp.model.startswith("bedrock:")
    assert resp.used_fallback_synthesizer is False
    assert mock_converse.call_args.kwargs["max_tokens"] == 1500


async def test_s3_store_and_sqs_dispatcher_with_mocked_boto3() -> None:
    store = S3ArtifactStore()
    mock_s3 = MagicMock()
    store._client = mock_s3

    with patch(
        "brahmastra.core.aws.get_settings",
        return_value=Settings(aws_s3_bucket="brahmastra-artifacts-test"),
    ):
        uri = await store.put_json(key="workspaces/w1/audit.json", payload={"seo_score": 92})
        assert uri == "s3://brahmastra-artifacts-test/workspaces/w1/audit.json"
        put_kwargs = mock_s3.put_object.call_args.kwargs
        assert put_kwargs["ServerSideEncryption"] == "AES256"

    # Empty bucket gracefully no-ops without AWS calls
    with patch("brahmastra.core.aws.get_settings", return_value=Settings(aws_s3_bucket="")):
        assert await store.put_json(key="x.json", payload={"a": 1}) is None

    dispatcher = SQSJobDispatcher()
    mock_sqs = MagicMock()
    mock_sqs.send_message.return_value = {"MessageId": "msg-123"}
    dispatcher._client = mock_sqs

    with patch(
        "brahmastra.core.aws.get_settings",
        return_value=Settings(aws_sqs_queue_url="https://sqs.ap-south-1.amazonaws.com/123/jobs"),
    ):
        msg_id = await dispatcher.enqueue(
            job_type="market_research", workspace_id="w1", payload={"topic": "coffee"}
        )
        assert msg_id == "msg-123"


def test_lambda_handler_handles_sqs_and_http_events(tmp_path: Path) -> None:
    # 1. SQS batch event with 1 valid + 1 malformed record reports partial batch failure
    sqs_res = handler(
        {
            "Records": [
                {"messageId": "ok-1", "body": json.dumps({"job_type": "audit", "workspace_id": "w1"})},
                {"messageId": "bad-2", "body": "{not-valid-json"},
            ]
        },
        None,
    )
    assert sqs_res == {"batchItemFailures": [{"itemIdentifier": "bad-2"}]}

    # 2. HTTP API v2 event routed cleanly through Mangum against isolated temp DB
    db_file = tmp_path / "lambda_test.db"
    isolated_app = create_app(database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
    isolated_mangum = Mangum(isolated_app, lifespan="on")

    http_event = {
        "version": "2.0",
        "routeKey": "GET /api/v1/health",
        "rawPath": "/api/v1/health",
        "rawQueryString": "",
        "headers": {"host": "127.0.0.1:8000"},
        "requestContext": {
            "http": {
                "method": "GET",
                "path": "/api/v1/health",
                "sourceIp": "127.0.0.1",
                "protocol": "HTTP/1.1",
                "userAgent": "pytest",
            }
        },
        "isBase64Encoded": False,
    }
    with patch("brahmastra.lambda_handler.api_handler", isolated_mangum):
        resp = handler(http_event, None)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["status"] == "ok"


async def test_background_job_retries_transient_errors_and_stops_on_permanent(tmp_path: Path) -> None:
    import pytest

    from brahmastra.core.database import create_engine_and_sessionmaker, init_db
    from brahmastra.models.entities import BackgroundJob, User, Workspace, WorkspaceMember
    from brahmastra.services.jobs import execute_background_job

    db_file = tmp_path / "jobs_retry.db"
    eng, session_factory = create_engine_and_sessionmaker(
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}"
    )
    await init_db(eng)

    async with session_factory() as db:
        user = User(email="retry@example.com", full_name="Retry Tester", hashed_password="x")
        db.add(user)
        await db.flush()
        ws = Workspace(owner_id=user.id, name="Retry WS", slug="retry-ws")
        db.add(ws)
        await db.flush()
        db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="owner"))
        transient_job = BackgroundJob(
            workspace_id=ws.id,
            created_by=user.id,
            job_type="market_research",
            payload_json={"topic": "coffee"},
            max_attempts=2,
        )
        perm_job = BackgroundJob(
            workspace_id=ws.id,
            created_by=user.id,
            job_type="market_research",
            payload_json={"topic": "coffee"},
            max_attempts=3,
        )
        db.add_all([transient_job, perm_job])
        await db.commit()
        t_id, p_id, ws_id = transient_job.id, perm_job.id, ws.id

    # Attempt 1 transient error -> marks 'retrying' and re-raises for SQS batchItemFailures
    with (
        patch("brahmastra.services.jobs.run_live_market_research", side_effect=RuntimeError("Bedrock 503")),
        pytest.raises(RuntimeError, match="Bedrock 503"),
    ):
        await execute_background_job(job_id=t_id, workspace_id=ws_id, session_factory=session_factory)

    # Attempt 2 hits max_attempts -> marks 'failed' and returns without re-raising
    with patch("brahmastra.services.jobs.run_live_market_research", side_effect=RuntimeError("Bedrock 503")):
        final_t = await execute_background_job(
            job_id=t_id, workspace_id=ws_id, session_factory=session_factory
        )
    assert final_t is not None and final_t.status == "failed" and final_t.attempts == 2

    # Permanent error -> marks 'failed' immediately on attempt 1 without re-raising
    with patch("brahmastra.services.jobs.run_live_market_research", side_effect=PermissionError("revoked")):
        final_p = await execute_background_job(
            job_id=p_id, workspace_id=ws_id, session_factory=session_factory
        )
    assert final_p is not None and final_p.status == "failed" and final_p.attempts == 1

    await eng.dispose()


async def test_production_llm_surfaces_errors_and_preflight_credits_fail_fast() -> None:
    import pytest
    from fastapi import HTTPException

    from brahmastra.models.entities import Workspace
    from brahmastra.services.credits import ensure_sufficient_credits

    router = ModelRouter()
    router.settings = Settings(
        environment="production",
        auth_secret="a" * 40,
        use_aws_bedrock=True,
    )
    with (
        patch("brahmastra.core.llm.bedrock_adapter.converse", side_effect=RuntimeError("throttled")),
        pytest.raises(RuntimeError, match="Bedrock completion failed"),
    ):
        await router.complete(messages=[{"role": "user", "content": "Plan"}], tier=ModelTier.FAST)

    low_ws = Workspace(owner_id="u1", name="Low", slug="low", credit_balance=2)
    with pytest.raises(HTTPException) as exc_info:
        ensure_sufficient_credits(low_ws, "boardroom_campaign")
    assert exc_info.value.status_code == 402


async def test_billing_secret_stream_charge_youtube_quota_and_job_idempotency(
    tmp_path: Path, monkeypatch
) -> None:
    import httpx
    import respx

    from brahmastra.core.config import get_settings
    from brahmastra.core.database import create_engine_and_sessionmaker, init_db
    from brahmastra.models.entities import User, Workspace
    from brahmastra.services.video_research import youtube_client
    from tests.conftest import open_test_client

    async def _reg(client, email: str, name: str) -> dict[str, str]:
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "full_name": name, "password": "StrongPassword123!"},
        )
        assert resp.status_code == 201
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    monkeypatch.setenv("BILLING_WEBHOOK_SECRET", "super-billing-secret-123")
    get_settings.cache_clear()
    try:
        async with open_test_client(tmp_path, name="hardening_flows.db") as client:
            h1 = await _reg(client, "one@agency.ai", "Owner One")
            h2 = await _reg(client, "two@agency.ai", "Owner Two")

            ws1 = (
                await client.post("/api/v1/workspaces", headers=h1, json={"name": "Brand One"})
            ).json()["id"]
            ws2 = (
                await client.post("/api/v1/workspaces", headers=h2, json={"name": "Brand Two"})
            ).json()["id"]

            bad_topup = await client.post(
                f"/api/v1/telemetry/credits/{ws1}/topup",
                headers=h1,
                json={"pack": "starter"},
            )
            assert bad_topup.status_code == 403
            ok_topup = await client.post(
                f"/api/v1/telemetry/credits/{ws1}/topup",
                headers={**h1, "X-Billing-Secret": "super-billing-secret-123"},
                json={"pack": "starter"},
            )
            assert ok_topup.status_code == 200
            assert ok_topup.json()["credit_balance"] == 2860

            sess = (
                await client.post(
                    "/api/v1/chat/sessions",
                    headers=h1,
                    json={"workspace_id": ws1, "mode": "video_research", "title": "Stream Test"},
                )
            ).json()
            stream_res = await client.post(
                f"/api/v1/chat/sessions/{sess['id']}/stream",
                headers=h1,
                json={"message": "Hook ideas for developer tutorials", "run_youtube_lookup": False},
            )
            assert stream_res.status_code == 200
            assert "event: complete" in stream_res.text

            msgs = (
                await client.get(f"/api/v1/chat/sessions/{sess['id']}/messages", headers=h1)
            ).json()
            assert [m["role"] for m in msgs] == ["user", "assistant"]
            ws1_after_stream = (await client.get(f"/api/v1/workspaces/{ws1}", headers=h1)).json()
            assert ws1_after_stream["credit_balance"] == 2858

            adapt_res = await client.post(
                "/api/v1/creative/adapt",
                headers=h1,
                json={
                    "workspace_id": ws1,
                    "title": "Launch Concept",
                    "campaign_concept": "One workspace for digital and print campaigns",
                    "target_formats": ["social_post", "billboard_brief"],
                },
            )
            assert adapt_res.status_code == 201
            ws1_after_adapt = (await client.get(f"/api/v1/workspaces/{ws1}", headers=h1)).json()
            assert ws1_after_adapt["credit_balance"] == 2848

            j1 = await client.post(
                "/api/v1/jobs/enqueue",
                headers=h1,
                json={"workspace_id": ws1, "job_type": "market_research", "idempotency_key": "shared-k"},
            )
            j2 = await client.post(
                "/api/v1/jobs/enqueue",
                headers=h2,
                json={"workspace_id": ws2, "job_type": "market_research", "idempotency_key": "shared-k"},
            )
            assert j1.status_code == 202 and j2.status_code == 202
            assert j1.json()["id"] != j2.json()["id"]
    finally:
        get_settings.cache_clear()

    monkeypatch.setenv("YOUTUBE_API_KEY", "yt-test-key")
    monkeypatch.setenv("YOUTUBE_DAILY_SEARCH_QUOTA", "1")
    get_settings.cache_clear()
    try:
        eng, sf = create_engine_and_sessionmaker(
            database_url=f"sqlite+aiosqlite:///{(tmp_path / 'yt_quota.db').as_posix()}"
        )
        await init_db(eng)
        async with sf() as db:
            u = User(email="yt@test.com", full_name="YT", hashed_password="h")
            db.add(u)
            await db.flush()
            ws = Workspace(owner_id=u.id, name="YT WS", slug="yt-ws")
            db.add(ws)
            await db.commit()

            with respx.mock:
                respx.get(youtube_client.SEARCH_URL).mock(
                    return_value=httpx.Response(
                        200,
                        json={
                            "items": [
                                {
                                    "id": {"videoId": "abc123"},
                                    "snippet": {
                                        "title": "Test Video",
                                        "channelTitle": "Chan",
                                        "publishedAt": "2026-12-01T00:00:00Z",
                                        "description": "Desc",
                                    },
                                }
                            ]
                        },
                    )
                )
                first = await youtube_client.search_videos_with_quota_guard(
                    db, workspace_id=ws.id, query="topic one"
                )
                assert first["status"] == "live_fetched"
                assert first["quota_used_today"] == 1
                second = await youtube_client.search_videos_with_quota_guard(
                    db, workspace_id=ws.id, query="topic two"
                )
                assert second["status"] == "quota_exhausted"
        await eng.dispose()
    finally:
        get_settings.cache_clear()


def test_secrets_manager_arn_resolution_and_pooler_connect_args() -> None:
    from brahmastra.core.database import create_engine_and_sessionmaker

    secret_map = {
        "arn:aws:secretsmanager:ap-southeast-2:123:secret:db": "postgresql://app:pass@ep-cool-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require",
        "arn:aws:secretsmanager:ap-southeast-2:123:secret:auth": "prod-auth-secret-with-more-than-32-characters",
        "arn:aws:secretsmanager:ap-southeast-2:123:secret:billing": "prod-billing-secret-xyz",
    }
    with patch.object(
        Settings,
        "_fetch_secret",
        side_effect=lambda arn, _region: secret_map[arn],
    ):
        s = Settings(
            environment="production",
            aws_region="ap-southeast-2",
            database_url_secret_arn="arn:aws:secretsmanager:ap-southeast-2:123:secret:db",
            auth_secret_arn="arn:aws:secretsmanager:ap-southeast-2:123:secret:auth",
            billing_webhook_secret_arn="arn:aws:secretsmanager:ap-southeast-2:123:secret:billing",
        )
    assert s.database_url.startswith("postgresql+asyncpg://")
    assert "ssl=require" in s.database_url
    assert s.auth_secret == secret_map["arn:aws:secretsmanager:ap-southeast-2:123:secret:auth"]
    assert s.billing_webhook_secret == secret_map["arn:aws:secretsmanager:ap-southeast-2:123:secret:billing"]

    with patch("brahmastra.core.database.create_async_engine") as mock_create_engine:
        create_engine_and_sessionmaker(database_url=s.database_url)
    assert mock_create_engine.call_args.kwargs["connect_args"] == {"statement_cache_size": 0}
