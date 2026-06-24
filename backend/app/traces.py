"""Structured trace recording + token/cost estimation.

A ``TraceRecorder`` accumulates the full execution record of one agent run and
builds the ``Trace`` ORM row persisted by the ``save_trace`` node. Captures: ordered
agent steps, per-call tool telemetry (name, input, output, latency, attempts, error),
total latency, retries, exceptions, token & cost estimates, and the final decision.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from .config import get_settings
from .models import Trace


def estimate_tokens(text: str | None) -> int:
    """Rough token estimate (~4 chars/token). Documented as an estimate."""
    if not text:
        return 0
    return max(1, round(len(text) / 4))


def estimate_cost(prompt_tokens: int, completion_tokens: int) -> float:
    """USD cost estimate from configured per-MTok pricing."""
    s = get_settings()
    return round(
        prompt_tokens / 1_000_000 * s.cost_input_per_mtok
        + completion_tokens / 1_000_000 * s.cost_output_per_mtok,
        6,
    )


class TraceRecorder:
    """Accumulates one run's observability data."""

    # Fixed token overhead approximating the system prompt + tool/context scaffolding.
    _PROMPT_OVERHEAD_TOKENS = 220

    def __init__(
        self,
        user_message: str,
        customer_id: Optional[int],
        order_id: Optional[int] = None,
        model: Optional[str] = None,
    ) -> None:
        self.trace_id = str(uuid.uuid4())
        self.user_message = user_message
        self.customer_id = customer_id
        self.order_id = order_id
        self.model = model

        self.steps: list[dict[str, Any]] = []
        self.tool_calls: list[dict[str, Any]] = []
        self.retries = 0
        self.exceptions: list[dict[str, Any]] = []

        self._t0 = time.perf_counter()

        # finalized fields
        self.decision: Optional[str] = None
        self.reason: Optional[str] = None
        self.reply: Optional[str] = None
        self.policy_rule: Optional[str] = None
        self.status: str = "ok"
        self.latency_ms: Optional[int] = None
        self.token_estimate: Optional[int] = None
        self.cost_estimate: Optional[float] = None
        # True once a real LLM call reported usage; flips the trace from estimated
        # to provider-measured token/cost numbers.
        self.tokens_actual: bool = False
        self._real_prompt_tokens: Optional[int] = None
        self._real_completion_tokens: Optional[int] = None
        self._real_cost: Optional[float] = None

    # --- accumulation ---------------------------------------------------
    def add_step(
        self,
        node: str,
        latency_ms: float,
        *,
        input: Any = None,
        output: Any = None,
    ) -> None:
        self.steps.append(
            {"node": node, "latency_ms": round(latency_ms, 2), "input": input, "output": output}
        )

    def add_tool_call(
        self,
        name: str,
        latency_ms: float,
        *,
        attempts: int = 1,
        input: Any = None,
        output: Any = None,
        error: Optional[str] = None,
    ) -> None:
        self.tool_calls.append(
            {
                "name": name,
                "input": input,
                "output": output,
                "latency_ms": round(latency_ms, 2),
                "attempts": attempts,
                "error": error,
            }
        )
        if attempts > 1:
            self.retries += attempts - 1

    def record_llm_usage(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        cost: Optional[float] = None,
    ) -> None:
        """Record REAL token usage (and provider cost, if returned) from an LLM
        call. Accumulates across calls so a multi-call run sums correctly."""
        self._real_prompt_tokens = (self._real_prompt_tokens or 0) + int(prompt_tokens)
        self._real_completion_tokens = (self._real_completion_tokens or 0) + int(completion_tokens)
        if cost is not None:
            self._real_cost = (self._real_cost or 0.0) + float(cost)
        self.tokens_actual = True

    def note_exception(self, where: str, error: BaseException) -> None:
        self.status = "error"
        self.exceptions.append({"where": where, "error": repr(error)})

    # --- finalization ---------------------------------------------------
    def finalize(
        self,
        *,
        decision: Optional[str],
        reason: Optional[str],
        reply: Optional[str],
        policy_rule: Optional[str] = None,
        status: Optional[str] = None,
    ) -> None:
        self.decision = decision
        self.reason = reason
        self.reply = reply
        self.policy_rule = policy_rule
        if status is not None:
            self.status = status
        self.latency_ms = int((time.perf_counter() - self._t0) * 1000)

        if self.tokens_actual and self._real_prompt_tokens is not None:
            # Real provider usage: use the reported token counts, and the
            # provider's actual cost when given (OpenRouter returns it), else
            # derive cost from the real tokens and the configured price table.
            prompt_tokens = self._real_prompt_tokens
            completion_tokens = self._real_completion_tokens or 0
            self.token_estimate = prompt_tokens + completion_tokens
            self.cost_estimate = (
                round(self._real_cost, 6)
                if self._real_cost is not None
                else estimate_cost(prompt_tokens, completion_tokens)
            )
        else:
            # Offline fallback (no LLM call): char-based estimate.
            prompt_tokens = estimate_tokens(self.user_message) + self._PROMPT_OVERHEAD_TOKENS
            completion_tokens = estimate_tokens(reply)
            self.token_estimate = prompt_tokens + completion_tokens
            self.cost_estimate = estimate_cost(prompt_tokens, completion_tokens)

    def to_trace(self) -> Trace:
        return Trace(
            trace_id=self.trace_id,
            created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            customer_id=self.customer_id,
            order_id=self.order_id,
            user_message=self.user_message,
            decision=self.decision,
            reason=self.reason,
            policy_rule=self.policy_rule,
            reply=self.reply,
            steps=self.steps,
            tool_calls=self.tool_calls,
            latency_ms=self.latency_ms,
            retries=self.retries,
            exceptions=self.exceptions or None,
            token_estimate=self.token_estimate,
            cost_estimate=self.cost_estimate,
            tokens_actual=self.tokens_actual,
            model=self.model,
            status=self.status,
        )
