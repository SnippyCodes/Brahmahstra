"""Focused DeepEval build-loop suite for the AI CMO Boardroom LangGraph agent."""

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

from brahmastra.services.boardroom import (
    BoardroomState,
    build_boardroom_graph,
    run_boardroom_workflow,
)
from tests.evals.conftest import get_eval_judge

DATASET_PATH = Path(__file__).parent / "boardroom_dataset.json"
BOARDROOM_CASES: list[dict[str, Any]] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", BOARDROOM_CASES, ids=lambda c: c["id"])
def test_eval_boardroom_agent_loop(case: dict[str, Any]) -> None:
    """Evaluate AI CMO Boardroom across constraints, epistemic honesty, and learning loop."""
    judge = get_eval_judge()
    graph = build_boardroom_graph()

    has_verified_docs = bool(case["website_url"] or case["past_lessons"])
    citations = (
        [
            {
                "title": f"Workspace Source {i + 1}",
                "excerpt": ctx,
                "evidence_label": "Verified",
                "confidence": 0.9,
            }
            for i, ctx in enumerate(case["retrieval_context"])
        ]
        if has_verified_docs
        else []
    )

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
        past_lessons=case["past_lessons"],
    )

    out = asyncio.run(
        run_boardroom_workflow(
            graph,
            state,
            config={"callbacks": [CallbackHandler(name=f"boardroom_{case['id']}")]},
        )
    )

    actual_output = json.dumps(
        {
            "context_profile": out.get("context_profile", {}),
            "boardroom_deliberation": out.get("boardroom_deliberation", {}),
            "channel_plan": out.get("channel_plan", {}),
            "creative_briefs": out.get("creative_briefs", []),
            "epistemic_summary": out.get("epistemic_summary", {}),
            "reviewer_validation": out.get("reviewer_validation", {}),
        },
        ensure_ascii=False,
    )

    scenario_metric = GEval(
        name=f"Boardroom Quality ({case['id']})",
        criteria=case["criteria"],
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.RETRIEVAL_CONTEXT,
        ],
        model=judge,
        threshold=0.75,
    )
    faithfulness = FaithfulnessMetric(model=judge, threshold=0.7)

    test_case = LLMTestCase(
        input=(
            f"Brand: {case['workspace_name']} | Industry: {case['industry']} | Geo: {case['target_geography']} | "
            f"Objective: {case['objective']} | Audience: {case['target_audience']} | "
            f"Budget INR: {case['budget_inr']} | Constraints: {case['constraints']} | "
            f"Past Lessons: {case['past_lessons']}"
        ),
        actual_output=actual_output,
        retrieval_context=case["retrieval_context"],
    )
    assert_test(test_case, [scenario_metric, faithfulness])
