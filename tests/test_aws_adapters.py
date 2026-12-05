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
