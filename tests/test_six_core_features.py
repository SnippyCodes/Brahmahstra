"""End-to-end verification of all 6 Project Brahmastra Core Prototype Features."""

from pathlib import Path

import httpx
import respx

from brahmastra.core.config import Settings
from tests.conftest import open_test_client


async def _auth_headers(client: httpx.AsyncClient, email: str, name: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_aws_bedrock_config_enables_live_llm_without_static_api_keys() -> None:
    s = Settings(use_aws_bedrock=True, primary_model="bedrock/amazon.nova-lite-v1:0")
    assert s.has_live_llm is True


@respx.mock
async def test_six_core_prototype_features_end_to_end(tmp_path: Path) -> None:
    async with open_test_client(tmp_path, name="test_six_core.db") as client:
        # Mock live competitor web page for Live Market Research Agent
        respx.get("https://competitor-one.example.com/").mock(
            return_value=httpx.Response(
                200,
                text=(
                    "<html><head><title>CompetitorOne — Digital Marketing Suite</title></head>"
                    "<body><h1>Automated Social Posts</h1>"
                    "<p>CompetitorOne focuses only on X and LinkedIn scheduling at $129/mo.</p></body></html>"
                ),
                headers={"content-type": "text/html"},
            )
        )

        headers = await _auth_headers(client, "cmo@brahmastra.dev", "Founder User")

        # Feature 1: Brand Workspace & Intelligence Profile (without requiring a URL)
        ws_resp = await client.post(
            "/api/v1/workspaces",
            headers=headers,
            json={
                "name": "DesiCraft Roasters",
                "industry": "Specialty Coffee & D2C",
                "primary_platform": "youtube",
                "target_geography": "Bengaluru & Mumbai, India",
                "brand_audience": "Urban coffee enthusiasts and cafe founders aged 22-40",
                "monthly_budget_inr": 120000,
            },
        )
        assert ws_resp.status_code == 201
        ws_id = ws_resp.json()["id"]

        profile_resp = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboard-profile",
            headers=headers,
            json={
                "business_description": "Single-origin Indian specialty coffee brand selling subscription beans and cafe tasting kits.",
                "products_services": ["Single-origin espresso beans", "Cold brew concentrate", "Home brewing workshops"],
                "target_audience": "Urban professionals and home brewers in Bengaluru and Mumbai",
                "industry": "Specialty Food & Beverage",
                "positioning": "Farm-traceable Indian specialty coffee without cafe markups",
                "existing_marketing_presence": ["Instagram Reels", "Local weekend farmers market pop-ups"],
                "competitors": ["Blue Tokai", "Third Wave Coffee"],
                "target_geography": "Bengaluru & Mumbai",
                "monthly_budget_inr": 120000,
            },
        )
        assert profile_resp.status_code == 200
        assert len(profile_resp.json()["documents"]) == 7

        # Review & edit saved brand voice doc
        voice_resp = await client.put(
            f"/api/v1/workspaces/{ws_id}/documents/brand_voice",
            headers=headers,
            json={
                "content_md": "# Brand Voice\nWarm, craft-obsessed, transparent about farm sourcing.",
                "evidence_label": "Verified",
            },
        )
        assert voice_resp.status_code == 200
        assert voice_resp.json()["version"] == 3

        # Feature 2: Live Market Research Agent (references, source dates, confidence levels)
        research_resp = await client.post(
            "/api/v1/research/market",
            headers=headers,
            json={
                "workspace_id": ws_id,
                "topic": "Specialty coffee D2C and offline tasting activations",
                "competitor_urls": ["https://competitor-one.example.com/"],
                "update_competitor_doc": True,
            },
        )
        assert research_resp.status_code == 201
        report = research_resp.json()
        assert report["overall_confidence"] in {"high", "medium", "low"}
        assert len(report["references_json"]) >= 1
        assert all("source_date" in r for r in report["references_json"])
        categories = {f["category"] for f in report["findings_json"]}
        assert {"industry", "competitors", "target_audience", "market_trends", "opportunities"} <= categories
        for finding in report["findings_json"]:
            assert finding["confidence_level"] in {"high", "medium", "low"}
            assert "source_date" in finding
            assert "references" in finding

        reports_list = await client.get(f"/api/v1/research/reports/{ws_id}", headers=headers)
        assert reports_list.status_code == 200
        assert len(reports_list.json()) == 1

        # Feature 3 & Feature 4: 6-Role AI CMO Boardroom + 12-Channel Digital & Traditional Planner
        camp_resp = await client.post(
            "/api/v1/workflows/boardroom/run",
            headers=headers,
            json={
                "workspace_id": ws_id,
                "title": "Bengaluru Omnichannel Roast Launch",
                "objective": "Drive 1,000 trial kit orders across Bengaluru & Mumbai",
                "budget_inr": 120000,
                "use_boardroom": True,
            },
        )
        assert camp_resp.status_code == 201
        camp = camp_resp.json()
        roles = {p["role"] for p in camp["strategy_json"]["boardroom_deliberation"]["perspectives"]}
        assert roles == {
            "AI CMO",
            "Market Research Analyst",
            "Audience Analyst",
            "Creative Strategist",
            "Performance Analyst",
            "Critical Reviewer",
        }
        channel_mix = camp["channel_mix_json"]
        assert len(channel_mix["digital_channels"]) == 6
        assert len(channel_mix["traditional_physical_channels"]) == 6
        assert len(channel_mix["budget_scenarios"]) == 3
        assert len(channel_mix["timeline_weeks"]) == 4

        # Feature 5: Creative & Production Studio (kit generation + omnichannel adaptation)
        kit_resp = await client.post(
            "/api/v1/creative/generate",
            headers=headers,
            json={
                "workspace_id": ws_id,
                "campaign_id": camp["id"],
                "title": "Farm-to-Cup 60s Challenge",
                "campaign_concept": "Show how single-origin Chikmagalur beans brew cafe-grade espresso at home in 60 seconds.",
                "target_audience": "Bengaluru tech & creative professionals",
                "key_message": "Freshly roasted, farm-traceable coffee at half the cafe price.",
            },
        )
        assert kit_resp.status_code == 201
        kit = kit_resp.json()
        for key in (
            "campaign_concepts",
            "social_media_ideas",
            "advertising_copy",
            "video_script",
            "radio_script",
            "billboard_brief",
            "storyboard",
            "moodboard",
            "production_checklist",
        ):
            assert key in kit["content_json"]

        adapt_resp = await client.post(
            "/api/v1/creative/adapt",
            headers=headers,
            json={
                "workspace_id": ws_id,
                "source_asset_id": kit["id"],
                "title": "Farm-to-Cup 60s Challenge",
                "campaign_concept": kit["concept_summary"],
                "target_formats": ["social_post", "billboard_brief", "radio_script", "print_flyer"],
            },
        )
        assert adapt_resp.status_code == 201
        adapted = adapt_resp.json()
        assert len(adapted) == 4
        assert {a["channel_category"] for a in adapted} == {"digital", "traditional"}

        assets_resp = await client.get(f"/api/v1/creative/assets/{ws_id}", headers=headers)
        assert assets_resp.status_code == 200
        assert len(assets_resp.json()) == 5

        # Feature 6: Campaign Execution Task Tracking + Spend/Clicks/Leads/Conversions/QR Intelligence
        queue_resp = await client.get(f"/api/v1/approvals/queue/{ws_id}", headers=headers)
        assert queue_resp.status_code == 200
        task_id = queue_resp.json()[0]["id"]

        task_update = await client.patch(
            f"/api/v1/approvals/queue/{task_id}/task",
            headers=headers,
            json={
                "assignee_name": "Riya (Growth Lead)",
                "progress_status": "in_review",
                "due_date": "2026-12-12T18:00:00Z",
                "deliverable_notes": "Print proof and QR UTM destination verified on iOS/Android.",
                "deliverable_url": "https://desicraft.example.com/qr-launch",
                "review_feedback": "Headline contrast approved; ready for sign-off.",
            },
        )
        assert task_update.status_code == 200
        updated_task = task_update.json()
        assert updated_task["assignee_name"] == "Riya (Growth Lead)"
        assert updated_task["progress_status"] == "in_review"
        assert updated_task["approval_status"] == "pending_review"

        # Approve & execute after review
        approve_resp = await client.post(
            f"/api/v1/approvals/queue/{task_id}/approve",
            headers=headers,
            json={"note": "Deliverable approved"},
        )
        assert approve_resp.status_code == 200
        exec_resp = await client.post(f"/api/v1/approvals/queue/{task_id}/execute", headers=headers)
        assert exec_resp.status_code == 200
        assert exec_resp.json()["approval_status"] == "executed"

        # Record digital + offline QR performance results
        outcome_resp = await client.post(
            "/api/v1/outcomes/record",
            headers=headers,
            json={
                "workspace_id": ws_id,
                "campaign_id": camp["id"],
                "channel_type": "traditional",
                "measurement_method": "qr_code_and_paid_ads",
                "hypothesis_summary": "Flyers + paid retargeting drive 100 trial kit conversions",
                "metrics": {
                    "target_value": 100,
                    "actual_value": 65,
                    "ad_spend": 40000,
                    "impressions": 50000,
                    "clicks": 900,
                    "leads": 220,
                    "conversions": 25,
                    "qr_scans": 180,
                    "revenue": 50000,
                },
            },
        )
        assert outcome_resp.status_code == 201
        outcome = outcome_resp.json()
        assert outcome["outcome_assessment"] == "underperformed"
        lessons_text = " ".join(outcome["lessons_learned_json"])
        assert "CPC:" in lessons_text
        assert "CPL" in lessons_text
        assert "CPA:" in lessons_text
        assert "QR-code scans" in lessons_text
        assert len(outcome["next_recommendations_json"]) >= 2
