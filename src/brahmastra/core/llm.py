"""Model-agnostic LLM gateway routing to Amazon Bedrock Converse, LiteLLM, or offline synthesis."""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from brahmastra.core.aws import bedrock_adapter
from brahmastra.core.config import get_settings


class ModelTier(StrEnum):
    """Task-appropriate model selection tiers for cost and latency control."""

    FAST = "fast"
    REASONING = "reasoning"
    CREATIVE = "creative"


@dataclass(slots=True)
class LLMResponse:
    """Standardized response payload with cost and latency telemetry."""

    content: str
    model: str
    tier: ModelTier
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    used_fallback_synthesizer: bool = False
    raw_metadata: dict[str, Any] = field(default_factory=dict)


class BudgetExceededError(RuntimeError):
    """Raised when a multi-step workflow would exceed its configured USD budget cap."""


class ModelRouter:
    """Routes prompts to Amazon Bedrock Converse, LiteLLM, or deterministic local synthesis."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def select_model(self, tier: ModelTier) -> str:
        """Select a configured model identifier based on workload tier and cloud provider."""
        if self.settings.bedrock_enabled:
            override = (
                self.settings.fast_model
                if tier == ModelTier.FAST
                else (
                    self.settings.reasoning_model
                    if tier == ModelTier.REASONING
                    else self.settings.primary_model
                )
            )
            if override.startswith("bedrock/"):
                return override.removeprefix("bedrock/")
            if tier == ModelTier.FAST:
                return self.settings.bedrock_fast_model_id
            if tier == ModelTier.REASONING:
                return self.settings.bedrock_reasoning_model_id
            return self.settings.bedrock_primary_model_id

        if tier == ModelTier.FAST:
            return self.settings.fast_model
        if tier == ModelTier.REASONING:
            return self.settings.reasoning_model
        return self.settings.primary_model

    async def complete(
        self,
        *,
        messages: list[dict[str, str]],
        tier: ModelTier = ModelTier.FAST,
        temperature: float = 0.3,
        max_tokens: int = 1200,
        response_format: dict[str, Any] | None = None,
        spent_budget_usd: float = 0.0,
        fallback_builder: Callable[[], str] | None = None,
    ) -> LLMResponse:
        """Execute an async completion with budget guardrails and resilient fallback."""
        if spent_budget_usd >= self.settings.max_workflow_budget_usd:
            raise BudgetExceededError(
                f"Workflow spend ${spent_budget_usd:.4f} reached cap ${self.settings.max_workflow_budget_usd:.4f}"
            )

        model = self.select_model(tier)
        start = time.perf_counter()

        if self.settings.bedrock_enabled:
            try:
                bedrock_tokens = min(int(max_tokens), int(self.settings.bedrock_max_tokens))
                res = await bedrock_adapter.converse(
                    model_id=model,
                    messages=messages,
                    max_tokens=bedrock_tokens,
                    temperature=temperature,
                )
                latency_ms = (time.perf_counter() - start) * 1000.0
                in_tok = res["input_tokens"]
                out_tok = res["output_tokens"]
                est_cost = (in_tok * 0.000003) + (out_tok * 0.000015)
                return LLMResponse(
                    content=self._clean_response(res["text"], response_format),
                    model=f"bedrock:{model}",
                    tier=tier,
                    prompt_tokens=in_tok,
                    completion_tokens=out_tok,
                    cost_usd=round(est_cost, 6),
                    latency_ms=round(latency_ms, 2),
                    used_fallback_synthesizer=False,
                )
            except Exception as exc:  # noqa: BLE001
                if not self.settings.should_fallback_on_llm_error:
                    raise RuntimeError(f"Bedrock completion failed for {model}: {exc}") from exc
                fallback_text = (
                    fallback_builder()
                    if fallback_builder is not None
                    else self._default_fallback(messages)
                )
                latency_ms = (time.perf_counter() - start) * 1000.0
                return LLMResponse(
                    content=fallback_text,
                    model=f"bedrock:{model}:fallback",
                    tier=tier,
                    cost_usd=0.0,
                    latency_ms=round(latency_ms, 2),
                    used_fallback_synthesizer=True,
                    raw_metadata={"bedrock_error": str(exc)},
                )

        if self.settings.has_live_llm:
            try:
                import litellm

                kwargs: dict[str, Any] = {
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "timeout": self.settings.llm_timeout_seconds,
                }
                if response_format is not None:
                    kwargs["response_format"] = response_format

                resp = await litellm.acompletion(**kwargs)
                latency_ms = (time.perf_counter() - start) * 1000.0
                content = resp.choices[0].message.content or ""
                usage = getattr(resp, "usage", None)
                prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
                completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)

                try:
                    cost_usd = float(litellm.completion_cost(completion_response=resp) or 0.0)
                except Exception:  # noqa: BLE001
                    cost_usd = (prompt_tokens * 0.0000015) + (completion_tokens * 0.000006)

                return LLMResponse(
                    content=self._clean_response(content, response_format),
                    model=model,
                    tier=tier,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cost_usd=round(cost_usd, 6),
                    latency_ms=round(latency_ms, 2),
                    used_fallback_synthesizer=False,
                )
            except Exception as exc:  # noqa: BLE001
                if not self.settings.should_fallback_on_llm_error:
                    raise RuntimeError(f"LLM completion failed for {model}: {exc}") from exc
                fallback_text = (
                    fallback_builder()
                    if fallback_builder is not None
                    else self._default_fallback(messages)
                )
                latency_ms = (time.perf_counter() - start) * 1000.0
                return LLMResponse(
                    content=fallback_text,
                    model=f"{model}:fallback",
                    tier=tier,
                    cost_usd=0.0,
                    latency_ms=round(latency_ms, 2),
                    used_fallback_synthesizer=True,
                    raw_metadata={"llm_error": str(exc)},
                )

        fallback_text = (
            fallback_builder()
            if fallback_builder is not None
            else self._default_fallback(messages)
        )
        latency_ms = (time.perf_counter() - start) * 1000.0
        return LLMResponse(
            content=fallback_text,
            model="deterministic-local-synthesizer",
            tier=tier,
            prompt_tokens=sum(len(m.get("content", "").split()) for m in messages),
            completion_tokens=len(fallback_text.split()),
            cost_usd=0.0,
            latency_ms=round(latency_ms, 2),
            used_fallback_synthesizer=True,
        )

    @staticmethod
    def _clean_response(text: str, response_format: dict[str, Any] | None) -> str:
        """Strip markdown code fences when JSON output was requested."""
        cleaned = text.strip()
        if response_format and response_format.get("type") == "json_object" and cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        return cleaned

    @staticmethod
    def _default_fallback(messages: list[dict[str, str]]) -> str:
        last_user = next(
            (m.get("content", "") for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        return json.dumps(
            {
                "mode": "local_synthesizer",
                "summary": f"Structured analysis generated without external LLM key for: {last_user[:240]}",
            }
        )


model_router = ModelRouter()
