"""OpenMinion runtime wrapper for one Struk turn.

Day 1 deliberately keeps the runtime thin: one real Agent call, real run
facts, and an honest aggregate of what the SDK reports. Tool calls, routing
profiles, approvals and claim grounding are added on Day 2 without changing
the API contract.
"""

from __future__ import annotations

import ast
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

from openminion import Agent

from struk.settings import Settings

TENANT_PROMPTS: dict[str, str] = {
    "retail": (
        "You are Struk, the support assistant for a small online retailer. "
        "Answer briefly and only from the tools and context you are given. "
        "If you do not have evidence, say that you cannot verify it and hold "
        "for a human. Never invent order data, policy, refunds, or dates."
    ),
    "cortensor": (
        "You are Struk, a read-only assistant for the Cortensor inference "
        "network. Answer only from the tool results you are given, include "
        "the observation time when quoting network statistics, and say when "
        "data is a bundled snapshot. Never invent live numbers. Out-of-scope "
        "requests must be held for a human, not answered or acted on."
    ),
}

TENANT_LABELS = {"retail": "Retail desk", "cortensor": "Cortensor"}


class RuntimeFailure(RuntimeError):
    """Raised when OpenMinion cannot complete a turn."""


_FAILURE_MARKERS = (
    "exceed the remaining token budget",
    "could not safely update the task conditions",
    "closure judgment unavailable",
    "could not produce a grounded",
    "couldn't provide a grounded",
)

_TOOL_CALL_PATTERN = re.compile(
    r"^\s*(?:file|exec|web|shell|browser|memory|artifact|skill|mcp|tool)\.[a-zA-Z_][\w.]*\s*\(",
    re.IGNORECASE,
)


def _looks_like_runtime_failure(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _FAILURE_MARKERS)


def _looks_like_leaked_tool_call(text: str) -> bool:
    """Catch a tool invocation rendered as prose when no tool ran.

    This is not a validation of model quality; it prevents the UI from
    presenting an internal call string as a support answer.
    """

    return bool(_TOOL_CALL_PATTERN.match(text))


@dataclass
class PhaseCost:
    name: str
    model: str
    input_tokens: int
    output_tokens: int
    calls: int
    cost_usd: float | None
    cost_is_estimate: bool
    source: str = "openminion.stats"

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "calls": self.calls,
            "cost_usd": self.cost_usd,
            "cost_is_estimate": self.cost_is_estimate,
            "source": self.source,
        }


@dataclass
class Turn:
    reply: str
    tenant: str
    model: str
    provider: str
    run_id: str | None
    session_id: str | None
    thread_id: str | None
    run_state: str | None
    stats: dict[str, Any]
    metadata: dict[str, Any]
    phases: list[PhaseCost] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def input_tokens(self) -> int:
        return int(self.stats.get("input_tokens", 0) or 0)

    @property
    def output_tokens(self) -> int:
        return int(self.stats.get("output_tokens", 0) or 0)

    @property
    def tool_calls(self) -> int:
        return int(self.stats.get("tool_calls", 0) or 0)

    @property
    def total_cost(self) -> float | None:
        known = [phase.cost_usd for phase in self.phases if phase.cost_usd is not None]
        return round(sum(known), 8) if known else None

    @property
    def cost_is_estimate(self) -> bool:
        return bool(self.phases) and all(phase.cost_is_estimate for phase in self.phases)


def configure_environment(settings: Settings) -> None:
    """Point OpenMinion at project-local state and config."""

    os.environ.setdefault("OPENMINION_HOME", str(settings.openminion_home))
    os.environ.setdefault("OPENMINION_DATA_ROOT", str(settings.openminion_data_root))


def _strip_identity_prefix(text: str) -> str:
    # OpenMinion currently prefixes replies with the agent profile name.
    return re.sub(r"^\s*struk\s*:\s*", "", text, flags=re.IGNORECASE).strip()


def _normalize_reply(text: str) -> str:
    """Return the user-facing answer, unwrapping the brain's JSON envelope.

    With an explicit empty tool list OpenMinion returns a structured
    ``{task_update, respond: {answer}}`` envelope. A bare text reply is kept
    as-is. We never expose internal envelopes in the chat UI.
    """

    cleaned = _strip_identity_prefix(text)
    if cleaned.startswith("respond("):
        # Some provider/brain paths serialize the final envelope as a Python-like
        # call: respond(answer="...", freshness="..."). Extract only the answer.
        match = re.search(
            r"respond\(\s*answer\s*=\s*(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')",
            cleaned,
            flags=re.DOTALL,
        )
        if match:
            token = match.group(1)
            try:
                value = (
                    json.loads(token)
                    if token.startswith('"')
                    else ast.literal_eval(token)
                )
            except (ValueError, SyntaxError, json.JSONDecodeError):
                value = token[1:-1]
            if isinstance(value, str) and value.strip():
                return value.strip()
        return cleaned
    if not cleaned.startswith("{"):
        return cleaned
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        return cleaned
    if not isinstance(payload, dict):
        return cleaned
    respond = payload.get("respond")
    if isinstance(respond, dict):
        for key in ("answer", "text", "message"):
            value = respond.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    for key in ("answer", "text", "message"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return cleaned


def _price(tokens: int, usd_per_mtok: float | None) -> float | None:
    if usd_per_mtok is None:
        return None
    return round((tokens / 1_000_000.0) * usd_per_mtok, 8)


def _phase_from_stats(settings: Settings, stats: dict[str, Any], model_name: str) -> list[PhaseCost]:
    model = model_name
    calls = int(stats.get("llm_calls", 0) or 0)
    input_tokens = int(stats.get("input_tokens", 0) or 0)
    output_tokens = int(stats.get("output_tokens", 0) or 0)
    cost = None
    if settings.input_usd_per_mtok is not None and settings.output_usd_per_mtok is not None:
        input_cost = _price(input_tokens, settings.input_usd_per_mtok) or 0.0
        output_cost = _price(output_tokens, settings.output_usd_per_mtok) or 0.0
        cost = round(input_cost + output_cost, 8)
    # The SDK exposes aggregate usage per turn, not per internal call. We keep
    # one phase and record the call breakdown separately so we never pretend to
    # know an attribution the runtime did not give us.
    return [
        PhaseCost(
            name="answer",
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            calls=calls,
            cost_usd=cost,
            cost_is_estimate=cost is not None,
            source="openminion.stats.aggregate",
        )
    ]


def run_turn(
    *,
    settings: Settings,
    tenant: str,
    message: str,
    session_id: str,
    model: str | None = None,
) -> Turn:
    """Run one real OpenMinion turn and return normalized facts."""

    if tenant not in TENANT_PROMPTS:
        raise RuntimeFailure(f"unknown tenant: {tenant}")
    configure_environment(settings)
    selected_model = model or settings.model
    try:
        with Agent(
            config_path=str(settings.openminion_config),
            agent_id="struk",
            instructions=TENANT_PROMPTS[tenant],
            model=selected_model,
            tools=[],
            session_id=session_id,
        ) as agent:
            result = agent.run(message, timeout_seconds=settings.turn_timeout_seconds)
    except Exception as exc:  # noqa: BLE001 - surfaced honestly by the API
        raise RuntimeFailure(f"{type(exc).__name__}: {exc}") from exc

    metadata = dict(result.metadata)
    stats = dict(result.stats)
    reply = _normalize_reply(result.text or "")
    if not reply:
        raise RuntimeFailure("runtime returned an empty reply")
    if _looks_like_runtime_failure(reply):
        raise RuntimeFailure(reply)
    if int(stats.get("tool_calls", 0) or 0) == 0 and _looks_like_leaked_tool_call(reply):
        raise RuntimeFailure(
            "the model returned a tool call as text, but no tool ran; "
            "the turn is held instead of shown as an answer"
        )
    phases = _phase_from_stats(settings, stats, selected_model)
    return Turn(
        reply=reply,
        tenant=tenant,
        model=selected_model,
        provider=str(metadata.get("provider") or "openai"),
        run_id=result.run_id,
        session_id=result.session_id,
        thread_id=result.thread_id,
        run_state=result.run_state,
        stats=stats,
        metadata=metadata,
        phases=phases,
        raw=dict(result.raw or {}),
    )
