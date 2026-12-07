"""End-to-end integration tests for auth, tenant isolation, onboarding, video chat, boardroom, approvals, outcomes & MCP."""

from pathlib import Path

import httpx
import respx
from httpx import AsyncClient

from tests.conftest import open_test_client

SAMPLE_HTML = (
    """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>CreatorFlow Studio — AI Video Workflow Platform</title>
  <meta name="description" content="CreatorFlow Studio helps video creators research high-retention topics, audit SEO/GEO visibility, and ship campaigns faster." />
  <link rel="canonical" href="https://creatorflow.example.com/" />
  <meta property="og:title" content="CreatorFlow Studio" />
  <meta property="og:description" content="Research high-retention topics and grow across search." />
  <meta property="og:image" content="https://creatorflow.example.com/og.png" />
  <meta name="twitter:card" content="summary_large_image" />
  <script type="application/ld+json">
    {"@context": "https://schema.org", "@type": "Organization", "name": "CreatorFlow Studio", "url": "https://creatorflow.example.com"}
  </script>
</head>
<body>
  <h1>Ship Smarter Video Campaigns With Evidence</h1>
  <h2>Why Creators Choose Research Over Guesswork</h2>
  <h2>How Our Workflow Integrates Search and Video</h2>
  <p>CreatorFlow Studio brings research, scripting, SEO audits, and offline activation briefs into one connected workspace. """
    + ("word " * 260)
    + """</p>
  <a href="/pricing">Pricing</a>
  <img src="/dashboard.png" alt="CreatorFlow Workspace Preview" />
</body>
</html>
"""
)


async def _register_and_headers(client: AsyncClient, email: str, name: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_health_and_request_telemetry_headers(tmp_path: Path) -> None:
    async with open_test_client(tmp_path) as client:
        resp = await client.get("/api/v1/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["capabilities"]["demo_reset_endpoint"] == "/api/v1/demo/reset"
        assert data["capabilities"]["live_ad_buying"] is False
        assert "x-request-id" in resp.headers
        assert "x-process-time-ms" in resp.headers


@respx.mock
async def test_full_cmo_creator_journey_and_tenant_isolation(tmp_path: Path) -> None:
    async with open_test_client(tmp_path) as client:
        # Mock external website responses deterministically
        respx.get("https://creatorflow.example.com/").mock(
            return_value=httpx.Response(200, text=SAMPLE_HTML, headers={"content-type": "text/html"})
        )
        respx.get("https://creatorflow.example.com/pricing").mock(
            return_value=httpx.Response(
                200,
                text="<html><head><title>Pricing</title></head><body><h1>Plans</h1><p>Pro tier $49/month</p></body></html>",
            )
        )
        respx.get("https://creatorflow.example.com/robots.txt").mock(
            return_value=httpx.Response(
                200,
                text="User-agent: *\nAllow: /\nSitemap: https://creatorflow.example.com/sitemap.xml\n",
            )
        )
        respx.get("https://creatorflow.example.com/sitemap.xml").mock(
            return_value=httpx.Response(
                200,
                text='<?xml version="1.0"?><urlset><url><loc>https://creatorflow.example.com/</loc></url></urlset>',
            )
        )
        respx.get("https://creatorflow.example.com/llms.txt").mock(
            return_value=httpx.Response(404, text="Not Found")
        )

        # 1. Register Owner A and Stranger B
        headers_a = await _register_and_headers(client, "founder@creatorflow.io", "Founder A")
        headers_b = await _register_and_headers(client, "other@competitor.io", "Stranger B")

        # 2. Owner A creates workspace
        ws_resp = await client.post(
            "/api/v1/workspaces",
            headers=headers_a,
            json={
                "name": "CreatorFlow Channel",
                "industry": "Creator Tech & Video SaaS",
                "primary_platform": "youtube",
                "target_geography": "India & US",
                "brand_audience": "Independent YouTube educators and boutique agencies",
                "monthly_budget_inr": 60000,
            },
        )
        assert ws_resp.status_code == 201
        ws_id = ws_resp.json()["id"]
        assert ws_resp.json()["credit_balance"] == 2000

        # Verify strict multi-tenant isolation: Stranger B gets 403
        forbidden = await client.get(f"/api/v1/workspaces/{ws_id}", headers=headers_b)
        assert forbidden.status_code == 403

        # 3. Auto-onboard from website URL (generates 7 docs, SEO/GEO baseline, Knowledge ingestion)
        onboard_resp = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboard-url",
            headers=headers_a,
            json={"website_url": "https://creatorflow.example.com/"},
        )
        assert onboard_resp.status_code == 200
        onboard_data = onboard_resp.json()
        assert len(onboard_data["documents"]) == 7
        assert onboard_data["scores"]["seo"] >= 85
        assert onboard_data["scores"]["geo"] < 100  # missing llms.txt detected
        assert onboard_data["credit_balance"] == 1990

        # Edit Brand Voice doc (1 on workspace creation -> 2 on onboarding -> 3 on manual edit)
        edit_doc = await client.put(
            f"/api/v1/workspaces/{ws_id}/documents/brand_voice",
            headers=headers_a,
            json={
                "content_md": "# Brand Voice\nDirect, engineering-first, zero fluff.",
                "evidence_label": "Verified",
            },
        )
        assert edit_doc.status_code == 200
        assert edit_doc.json()["version"] == 3

        # 4. Run standalone SEO/GEO Audit & queue fixes
        audit_resp = await client.post(
            "/api/v1/seo/audit",
            headers=headers_a,
            json={
                "workspace_id": ws_id,
                "target_url": "https://creatorflow.example.com/",
                "queue_top_fixes": True,
            },
        )
        assert audit_resp.status_code == 201
        assert any(i["code"] == "missing_llms_txt" for i in audit_resp.json()["issues_json"])

        # 5. Ingest Knowledge Brain transcript and verify BM25 search citations
        ingest_resp = await client.post(
            "/api/v1/knowledge/ingest-text",
            headers=headers_a,
            json={
                "workspace_id": ws_id,
                "title": "Audience Interview: Hook Retention Problems",
                "content": "Creators repeatedly struggle with weak 0-15 second video hooks and disconnected SEO metadata across YouTube and blogs.",
                "source_type": "transcript",
            },
        )
        assert ingest_resp.status_code == 201

        search_resp = await client.get(
            f"/api/v1/knowledge/search/{ws_id}",
            headers=headers_a,
            params={"q": "video hooks retention SEO"},
        )
        assert search_resp.status_code == 200
        assert len(search_resp.json()["citations"]) >= 1

        # 6. Content Creator Video Research Chatbot (JSON + SSE Stream)
        sess_resp = await client.post(
            "/api/v1/chat/sessions",
            headers=headers_a,
            json={"workspace_id": ws_id, "mode": "video_research", "title": "Q4 Hook Lab"},
        )
        assert sess_resp.status_code == 201
        session_id = sess_resp.json()["id"]

        msg_resp = await client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            headers=headers_a,
            json={
                "message": "Research high-retention YouTube video ideas on fixing weak 0-15s video hooks and SEO metadata"
            },
        )
        assert msg_resp.status_code == 200
        msg_data = msg_resp.json()
        assert len(msg_data["citations_json"]) >= 1
        angles = msg_data["structured_payload_json"]["video_angles"]
        assert len(angles) == 3
        assert len(angles[0]["hooks"]) == 3
        assert len(msg_data["structured_payload_json"]["missing_data"]) >= 1  # YouTube key notice

        # Verify SSE streaming response
        stream_resp = await client.post(
            f"/api/v1/chat/sessions/{session_id}/stream",
            headers=headers_a,
            json={"message": "Give me a tutorial hook for video SEO"},
        )
        assert stream_resp.status_code == 200
        assert "event: status" in stream_resp.text
        assert "event: citations" in stream_resp.text
        assert "event: complete" in stream_resp.text

        # Promote researched angle into Content Brain video pipeline
        concept_resp = await client.post(
            "/api/v1/videos/concepts",
            headers=headers_a,
            json={
                "workspace_id": ws_id,
                "source_session_id": session_id,
                "title": angles[0]["title"],
                "topic": "Fixing weak 0-15s video hooks",
                "hooks": angles[0]["hooks"],
                "angle": angles[0]["angle_type"],
                "repurposing": angles[0]["repurposing_plan"],
            },
        )
        assert concept_resp.status_code == 201
        concept_id = concept_resp.json()["id"]

        stage_resp = await client.patch(
            f"/api/v1/videos/concepts/{concept_id}/stage",
            headers=headers_a,
            json={"stage": "pre_production"},
        )
        assert stage_resp.status_code == 200
        assert stage_resp.json()["stage"] == "pre_production"

        lib_resp = await client.get("/api/v1/videos/launch-library")
        assert lib_resp.status_code == 200
        assert lib_resp.json()["total"] >= 5

        # 7. Run 7-Step AI Boardroom Workflow (Digital + Traditional Omnichannel)
        camp_resp = await client.post(
            "/api/v1/workflows/boardroom/run",
            headers=headers_a,
            json={
                "workspace_id": ws_id,
                "title": "India & US Creator Launch",
                "objective": "Acquire 200 active creator teams across India and US in 30 days",
                "budget_inr": 60000,
                "use_boardroom": True,
            },
        )
        assert camp_resp.status_code == 201
        camp_data = camp_resp.json()
        assert len(camp_data["channel_mix_json"]["digital_channels"]) >= 3
        assert len(camp_data["channel_mix_json"]["traditional_physical_channels"]) >= 2
        assert "dissent" in camp_data["strategy_json"]["boardroom_deliberation"]
        assert len(camp_data["briefs_json"]) >= 3
        campaign_id = camp_data["id"]

        # 8. Human-in-the-Loop Approval Gate & Idempotency
        queue_resp = await client.get(f"/api/v1/approvals/queue/{ws_id}", headers=headers_a)
        assert queue_resp.status_code == 200
        queue_items = queue_resp.json()
        assert len(queue_items) >= 3
        item_id = queue_items[0]["id"]

        # Executing before approval MUST fail (409)
        premature_exec = await client.post(
            f"/api/v1/approvals/queue/{item_id}/execute", headers=headers_a
        )
        assert premature_exec.status_code == 409

        # Approve then execute twice (idempotent)
        approve_resp = await client.post(
            f"/api/v1/approvals/queue/{item_id}/approve",
            headers=headers_a,
            json={"note": "Approved for week 1 sprint"},
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["approval_status"] == "approved"

        exec_1 = await client.post(f"/api/v1/approvals/queue/{item_id}/execute", headers=headers_a)
        exec_2 = await client.post(f"/api/v1/approvals/queue/{item_id}/execute", headers=headers_a)
        assert exec_1.status_code == 200
        assert exec_2.status_code == 200
        assert exec_1.json()["approval_status"] == "executed"
        assert exec_1.json()["execution_result_json"]["handoff_status"] == "handoff_brief_ready"
        assert exec_1.json()["execution_result_json"]["live_execution"] is False

        # 9. Learning Loop Outcome Tracking
        outcome_resp = await client.post(
            "/api/v1/outcomes/record",
            headers=headers_a,
            json={
                "workspace_id": ws_id,
                "campaign_id": campaign_id,
                "video_concept_id": concept_id,
                "channel_type": "digital",
                "measurement_method": "youtube_analytics",
                "hypothesis_summary": "Myth-buster hook drives higher initial CTR and signups",
                "metrics": {
                    "target_value": 100,
                    "actual_value": 125,
                    "ctr_percent": 6.4,
                    "avg_view_duration_percent": 52.0,
                },
            },
        )
        assert outcome_resp.status_code == 201
        assert outcome_resp.json()["outcome_assessment"] == "exceeded"

        # 10. Telemetry, Credit Topup & Audit Logs
        topup = await client.post(
            f"/api/v1/telemetry/credits/{ws_id}/topup",
            headers=headers_a,
            json={"pack": "starter"},
        )
        assert topup.status_code == 200
        assert topup.json()["credits_added"] == 860

        telemetry = await client.get(f"/api/v1/telemetry/credits/{ws_id}", headers=headers_a)
        assert telemetry.status_code == 200
        assert len(telemetry.json()["transactions"]) >= 3

        audits = await client.get(f"/api/v1/telemetry/audit-logs/{ws_id}", headers=headers_a)
        assert audits.status_code == 200
        assert len(audits.json()) >= 4

        # 11. Team Invite & RBAC Viewer Boundary
        invite_resp = await client.post(
            f"/api/v1/workspaces/{ws_id}/invite",
            headers=headers_a,
            json={"email": "other@competitor.io", "role": "viewer"},
        )
        assert invite_resp.status_code == 201
        viewer_read = await client.get(f"/api/v1/workspaces/{ws_id}", headers=headers_b)
        assert viewer_read.status_code == 200
        viewer_edit = await client.put(
            f"/api/v1/workspaces/{ws_id}/documents/brand_voice",
            headers=headers_b,
            json={"content_md": "Unauthorized overwrite"},
        )
        assert viewer_edit.status_code == 403

        # 12. MCP Endpoint (requires Bearer JWT + workspace RBAC)
        mcp_unauth = await client.post(
            "/mcp/",
            headers={"Accept": "application/json, text/event-stream"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert mcp_unauth.status_code == 401

        mcp_list = await client.post(
            "/mcp/",
            headers={**headers_a, "Accept": "application/json, text/event-stream"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert mcp_list.status_code == 200
        assert "audit_url_seo_geo" in mcp_list.text
        assert "get_workspace_brand_context" in mcp_list.text

        headers_outsider = await _register_and_headers(client, "outsider@unauthorized.io", "Outsider C")
        mcp_outsider = await client.post(
            "/mcp/",
            headers={**headers_outsider, "Accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "get_workspace_brand_context",
                    "arguments": {"workspace_id": ws_id},
                },
            },
        )
        assert mcp_outsider.status_code == 200
        assert '"isError":true' in mcp_outsider.text.replace(" ", "")

        mcp_call = await client.post(
            "/mcp/",
            headers={**headers_a, "Accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "build_utm_link",
                    "arguments": {
                        "base_url": "https://creatorflow.example.com",
                        "preset": "qr_code",
                        "utm_campaign": "delhi-meetup",
                    },
                },
            },
        )
        assert mcp_call.status_code == 200
        assert "offline-print" in mcp_call.text

        # 13. Deterministic Demo Mode reset (idempotent & zero LLM spend)
        demo_1 = await client.post("/api/v1/demo/reset", headers=headers_a)
        assert demo_1.status_code == 201
        demo_ws_id = demo_1.json()["workspace_id"]
        demo_2 = await client.post("/api/v1/demo/reset", headers=headers_a)
        assert demo_2.status_code == 201
        assert demo_2.json()["workspace_id"] != demo_ws_id
        demo_docs = await client.get(f"/api/v1/workspaces/{demo_2.json()['workspace_id']}/documents", headers=headers_a)
        assert demo_docs.status_code == 200
        assert len(demo_docs.json()) == 7
