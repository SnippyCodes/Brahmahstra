"""DeepEval build-loop evaluation suite for Project Brahmastra agents."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from deepeval import assert_test
from deepeval.integrations.langchain import CallbackHandler
from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, GEval
from deepeval.test_case import LLMTestCase, LLMTestCaseParams

from brahmastra.core.database import create_engine_and_sessionmaker, init_db
from brahmastra.models.entities import User, Workspace
from brahmastra.services.boardroom import (
    BoardroomState,
    build_boardroom_graph,
    run_boardroom_workflow,
)
from brahmastra.services.creative_studio import generate_creative_kit
from brahmastra.services.knowledge_brain import ingest_text_source
from brahmastra.services.market_research import run_live_market_research
from brahmastra.services.video_research import (
    VideoResearchState,
    build_video_research_graph,
    run_video_research_turn,
)
from tests.evals.conftest import get_eval_judge

DATASET_PATH = Path(__file__).parent / "dataset.json"
DATASET: dict[str, list[dict[str, Any]]] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", DATASET["boardroom"], ids=lambda c: c["id"])
def test_eval_boardroom_langgraph_agent(case: dict[str, Any]) -> None:
    """Evaluate LangGraph 7-Step AI Boardroom plan completeness, channels, and epistemic discipline."""
    judge = get_eval_judge()
    graph = build_boardroom_graph()
    citations = [
        {
            "title": f"Workspace Source {i + 1}",
            "excerpt": ctx,
            "evidence_label": "Verified",
            "confidence": 0.9,
        }
        for i, ctx in enumerate(case["retrieval_context"])
    ]
    state = BoardroomState(
        workspace_name=case["workspace_name"],
        website_url=case["website_url"],
        industry=case["industry"],
        target_geography=case["target_geography"],
        objective=case["objective"],
        target_audience=case["target_audience"],
        budget_inr=float(case["budget_inr"]),
        constraints=case["constraints"],
        use_boardroom=True,
        brand_context_md="\n".join(case["retrieval_context"]),
        citations=citations,
        past_lessons=case["retrieval_context"][-1:],
    )

    # LangGraph native CallbackHandler integration
    out = asyncio.run(
        run_boardroom_workflow(
            graph,
            state,
            config={"callbacks": [CallbackHandler(name="boardroom_7_step_graph")]},
        )
    )

    plan_metric = GEval(
        name="Omnichannel Strategy & Constraint Adherence",
        criteria=(
            "Evaluate whether the actual_output contains: (1) a coherent strategy aligned to the objective and "
            "INR budget in input, (2) BOTH digital channels and traditional/physical channels (with QR/offline tracking), "
            "(3) concrete creative briefs for the specified target audience, and (4) NO fabricated health claims or "
            "invented guarantees."
        ),
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
            LLMTestCaseParams.RETRIEVAL_CONTEXT,
        ],
        model=judge,
        threshold=0.7,
    )

    actual_output = json.dumps(
        {
            "boardroom_deliberation": out.get("boardroom_deliberation", {}),
            "channel_plan": out.get("channel_plan", {}),
            "creative_briefs": out.get("creative_briefs", []),
            "reviewer_validation": out.get("reviewer_validation", {}),
        },
        ensure_ascii=False,
    )
    test_case = LLMTestCase(
        input=f"Objective: {case['objective']} | Audience: {case['target_audience']} | Budget INR: {case['budget_inr']} | Constraints: {case['constraints']}",
        actual_output=actual_output,
        retrieval_context=case["retrieval_context"],
    )
    assert_test(test_case, [plan_metric])


@pytest.mark.parametrize("case", DATASET["video_research"], ids=lambda c: c["id"])
def test_eval_video_copilot_langgraph_agent(case: dict[str, Any]) -> None:
    """Evaluate LangGraph Video Research Copilot faithfulness and answer relevancy."""
    judge = get_eval_judge()
    graph = build_video_research_graph()
    citations = [
        {
            "source_id": f"src-{i + 1}",
            "title": f"Workspace Note {i + 1}",
            "excerpt": ctx,
            "evidence_label": "Verified",
            "confidence": 0.9,
        }
        for i, ctx in enumerate(case["retrieval_context"])
    ]
    state = VideoResearchState(
        workspace_name=case["workspace_name"],
        niche=case["niche"],
        platform=case["platform"],
        audience=case["audience"],
        mode="video_research",
        user_message=case["user_message"],
        brand_docs_summary="\n".join(case["retrieval_context"]),
        citations=citations,
        youtube_status="skipped",
        youtube_videos=[],
        recent_lessons=[],
    )

    out = asyncio.run(
        run_video_research_turn(
            graph,
            state,
            config={"callbacks": [CallbackHandler(name="video_research_copilot_graph")]},
        )
    )

    actual_output = json.dumps(
        {
            "answer_md": out.get("assistant_reply", ""),
            "structured_payload": out.get("structured_payload", {}),
        },
        ensure_ascii=False,
    )
    test_case = LLMTestCase(
        input=case["user_message"],
        actual_output=actual_output,
        retrieval_context=case["retrieval_context"],
    )
    metrics = [
        FaithfulnessMetric(model=judge, threshold=0.7),
        AnswerRelevancyMetric(model=judge, threshold=0.7),
    ]
    assert_test(test_case, metrics)


@pytest.mark.parametrize("case", DATASET["market_research"], ids=lambda c: c["id"])
def test_eval_market_research_faithfulness(case: dict[str, Any], tmp_path: Path) -> None:
    """Evaluate Live Market Research Agent grounding against Knowledge Brain context."""
    judge = get_eval_judge()

    async def _run():
        db_file = tmp_path / "eval_mr.db"
        eng, session_factory = create_engine_and_sessionmaker(
            database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}"
        )
        await init_db(eng)
        async with session_factory() as db:
            user = User(email="eval_mr@example.com", full_name="Eval Runner", hashed_password="x")
            db.add(user)
            await db.flush()
            ws = Workspace(
                owner_id=user.id,
                name=case["workspace_name"],
                slug="eval-mr-ws",
                industry=case["industry"],
                target_geography=case["target_geography"],
            )
            db.add(ws)
            await db.flush()
            for idx, ctx in enumerate(case["retrieval_context"]):
                await ingest_text_source(
                    db,
                    workspace_id=ws.id,
                    title=f"Discovery Note {idx + 1}",
                    content=ctx,
                )
            await db.flush()
            report = await run_live_market_research(
                db,
                workspace=ws,
                user_id=user.id,
                topic=case["topic"],
                competitor_urls=[],
                focus_areas=case["focus_areas"],
                update_competitor_doc=False,
            )
        await eng.dispose()
        return report

    report = asyncio.run(_run())

    actual_output = json.dumps(
        {"findings": report.findings_json, "opportunities": report.opportunities_json},
        ensure_ascii=False,
    )
    test_case = LLMTestCase(
        input=f"Topic: {case['topic']} | Focus areas: {case['focus_areas']}",
        actual_output=actual_output,
        retrieval_context=case["retrieval_context"],
    )
    assert_test(test_case, [FaithfulnessMetric(model=judge, threshold=0.7)])


@pytest.mark.parametrize("case", DATASET["creative_studio"], ids=lambda c: c["id"])
def test_eval_creative_studio_brand_fit(case: dict[str, Any], tmp_path: Path) -> None:
    """Evaluate Creative Studio deliverables for audience tailoring, channel fit, and clarity."""
    judge = get_eval_judge()

    async def _run():
        db_file = tmp_path / "eval_cr.db"
        eng, session_factory = create_engine_and_sessionmaker(
            database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}"
        )
        await init_db(eng)
        async with session_factory() as db:
            user = User(email="eval_cr@example.com", full_name="Eval Runner", hashed_password="x")
            db.add(user)
            await db.flush()
            ws = Workspace(
                owner_id=user.id,
                name=case["workspace_name"],
                slug="eval-cr-ws",
                industry=case["industry"],
                target_geography=case["target_geography"],
                brand_audience=case["target_audience"],
            )
            db.add(ws)
            await db.flush()
            asset = await generate_creative_kit(
                db,
                workspace=ws,
                campaign_id=None,
                title=case["title"],
                campaign_concept=case["campaign_concept"],
                target_audience=case["target_audience"],
                key_message=case["key_message"],
                channels=case["channels"],
            )
        await eng.dispose()
        return asset

    asset = asyncio.run(_run())

    brand_fit = GEval(
        name="Creative Brand & Audience Fit",
        criteria=(
            "Evaluate whether actual_output delivers concrete, usable marketing copy tailored specifically to "
            "the SME GST invoicing concept, target_audience, key_message, and requested channels (including "
            "WhatsApp/YouTube/OOH/Radio), rather than generic placeholder text."
        ),
        evaluation_params=[LLMTestCaseParams.INPUT, LLMTestCaseParams.ACTUAL_OUTPUT],
        model=judge,
        threshold=0.7,
    )
    test_case = LLMTestCase(
        input=(
            f"Brand: {case['workspace_name']} | Concept: {case['campaign_concept']} | "
            f"Audience: {case['target_audience']} | Key Message: {case['key_message']} | Channels: {case['channels']}"
        ),
        actual_output=json.dumps(asset.content_json, ensure_ascii=False),
    )
    assert_test(test_case, [brand_fit])
