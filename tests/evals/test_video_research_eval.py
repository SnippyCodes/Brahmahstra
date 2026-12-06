"""Focused DeepEval build-loop suite for LangGraph Video Research Copilot."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from deepeval import assert_test
from deepeval.integrations.langchain import CallbackHandler
from deepeval.metrics import FaithfulnessMetric, GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams

from brahmastra.services.video_research import (
    VideoResearchState,
    build_video_research_graph,
    run_video_research_turn,
)
from tests.evals.conftest import get_eval_judge

DATASET_PATH = Path(__file__).parent / "video_research_dataset.json"
VR_CASES: list[dict[str, Any]] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", VR_CASES, ids=lambda c: c["id"])
def test_eval_video_research_loop(case: dict[str, Any]) -> None:
    """Evaluate LangGraph Video Research Copilot across grounding, lessons, and repurposing."""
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
        mode=case["mode"],
        user_message=case["user_message"],
        brand_docs_summary="\n".join(case["retrieval_context"]),
        citations=citations,
        youtube_status="skipped",
        youtube_videos=[],
        recent_lessons=case["recent_lessons"],
    )

    out = asyncio.run(
        run_video_research_turn(
            graph,
            state,
            config={"callbacks": [CallbackHandler(name=f"video_research_{case['id']}")]},
        )
    )

    actual_output = json.dumps(
        {
            "assistant_reply": out.get("assistant_reply", ""),
            "structured_payload": out.get("structured_payload", {}),
        },
        ensure_ascii=False,
    )

    quality = GEval(
        name=f"Video Research Quality ({case['id']})",
        criteria=case["criteria"],
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.RETRIEVAL_CONTEXT,
        ],
        model=judge,
        threshold=0.75,
        async_mode=False,
    )
    faithfulness = FaithfulnessMetric(model=judge, threshold=0.7, async_mode=False)
    test_case = LLMTestCase(
        input=case["user_message"],
        actual_output=actual_output,
        retrieval_context=case["retrieval_context"],
    )
    assert_test(test_case, [quality, faithfulness])
