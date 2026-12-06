"""Pytest configuration and DeepEval judge setup for tests/evals/."""

import os
import sys

import pytest
from deepeval.models import LiteLLMModel


def _evals_requested(config: pytest.Config) -> bool:
    if os.getenv("RUN_EVALS") == "1":
        return True
    if os.getenv("DEEPEVAL_IDENTIFIER") or "deepeval" in Path(sys.argv[0]).name.lower():
        return True
    return any("evals" in str(arg) for arg in config.args)


def Path(val: str):  # small local import-free path helper
    from pathlib import Path as _P

    return _P(val)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Keep default `pytest` offline/fast; run evals via `deepeval test run` or `RUN_EVALS=1`."""
    if _evals_requested(config):
        return
    skip_marker = pytest.mark.skip(reason="Run via `deepeval test run tests/evals/` or RUN_EVALS=1")
    for item in items:
        if "evals" in str(item.fspath):
            item.add_marker(skip_marker)


def get_eval_judge() -> LiteLLMModel:
    """Build DeepEval LLM judge routed to OpenRouter (or OpenAI if configured)."""
    api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
    if not api_key:
        pytest.skip("OPENROUTER_API_KEY or OPENAI_API_KEY required for DeepEval judge")
    model_name = os.getenv("DEEPEVAL_JUDGE_MODEL") or (
        "openrouter/openai/gpt-4o-mini" if os.getenv("OPENROUTER_API_KEY") else "gpt-4o-mini"
    )
    return LiteLLMModel(
        model=model_name,
        api_key=api_key,
        temperature=0.0,
        generation_kwargs={"max_tokens": 450},
    )
