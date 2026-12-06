"""Focused DeepEval build-loop suite for Live Market Research Agent."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from deepeval import assert_test
from deepeval.metrics import FaithfulnessMetric, GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams

from brahmastra.core.database import create_engine_and_sessionmaker, init_db
from brahmastra.models.entities import User, Workspace
from brahmastra.services.knowledge_brain import ingest_text_source
from brahmastra.services.market_research import run_live_market_research
from tests.evals.conftest import get_eval_judge

DATASET_PATH = Path(__file__).parent / "market_research_dataset.json"
MR_CASES: list[dict[str, Any]] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", MR_CASES, ids=lambda c: c["id"])
def test_eval_market_research_loop(case: dict[str, Any], tmp_path: Path) -> None:
    """Evaluate Live Market Research Agent grounding, custom focus areas, and epistemic honesty."""
    judge = get_eval_judge()

    async def _run() -> str:
        db_file = tmp_path / f"{case['id']}.db"
        eng, session_factory = create_engine_and_sessionmaker(
            database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}"
        )
        await init_db(eng)
        async with session_factory() as db:
            user = User(email=f"{case['id']}@example.com", full_name="Eval Runner", hashed_password="x")
            db.add(user)
            await db.flush()
            ws = Workspace(
                owner_id=user.id,
                name=case["workspace_name"],
                slug=f"eval-{case['id']}",
                industry=case["industry"],
                target_geography=case["target_geography"],
            )
            db.add(ws)
            await db.flush()

            if case.get("seed_kb", True):
                for idx, ctx in enumerate(case["retrieval_context"]):
                    await ingest_text_source(
                        db,
                        workspace_id=ws.id,
                        title=f"Workspace Note {idx + 1}",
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
            payload = {
                "overall_confidence": report.overall_confidence,
                "evidence_label": report.evidence_label,
                "findings": report.findings_json,
                "opportunities": report.opportunities_json,
                "references_count": len(report.references_json),
            }
        await eng.dispose()
        return json.dumps(payload, ensure_ascii=False)

    actual_output = asyncio.run(_run())
    quality = GEval(
        name=f"Market Research Quality ({case['id']})",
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
        input=f"Topic: {case['topic']} | Focus Areas: {case['focus_areas']}",
        actual_output=actual_output,
        retrieval_context=case["retrieval_context"],
    )
    assert_test(test_case, [quality, faithfulness])
