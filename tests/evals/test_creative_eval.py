"""Focused DeepEval build-loop suite for Creative & Production Studio."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from deepeval import assert_test
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams

from brahmastra.core.database import create_engine_and_sessionmaker, init_db
from brahmastra.models.entities import BrandDocument, User, Workspace
from brahmastra.services.creative_studio import (
    adapt_concept_across_formats,
    generate_creative_kit,
)
from tests.evals.conftest import get_eval_judge

DATASET_PATH = Path(__file__).parent / "creative_dataset.json"
CREATIVE_CASES: list[dict[str, Any]] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CREATIVE_CASES, ids=lambda c: c["id"])
def test_eval_creative_studio_loop(case: dict[str, Any], tmp_path: Path) -> None:
    """Evaluate Creative Studio kit generation and multi-format adaptation."""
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
                brand_audience=case["target_audience"],
            )
            db.add(ws)
            await db.flush()
            db.add(
                BrandDocument(
                    workspace_id=ws.id,
                    doc_type="brand_voice",
                    title="Brand Voice",
                    content_md=case["brand_voice"],
                )
            )
            await db.flush()

            if case["mode"] == "adapt":
                assets = await adapt_concept_across_formats(
                    db,
                    workspace=ws,
                    source_asset_id=None,
                    title=case["title"],
                    campaign_concept=case["campaign_concept"],
                    target_formats=case["target_formats"],
                )
                payload = [{"format": a.target_format, "content": a.content_json} for a in assets]
            else:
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
                payload = asset.content_json
        await eng.dispose()
        return json.dumps(payload, ensure_ascii=False)

    actual_output = asyncio.run(_run())
    metric = GEval(
        name=f"Creative Quality ({case['id']})",
        criteria=case["criteria"],
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        model=judge,
        threshold=0.75,
    )
    test_case = LLMTestCase(
        input=(
            f"Brand: {case['workspace_name']} | Brand Voice: {case['brand_voice']} | "
            f"Concept: {case['campaign_concept']} | Audience: {case['target_audience']} | "
            f"Key Message: {case['key_message']}"
        ),
        actual_output=actual_output,
    )
    assert_test(test_case, [metric])
