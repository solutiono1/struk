"""OpenMinion runtime wrapper for one Struk turn.

The runtime is deliberately thin around the SDK: one real Agent call per turn,
explicit tenant tools, the SDK's approval callback for write actions, and facts
taken from AgentRunResult. Routing and grounding are separate modules so each
piece can be tested without a model call.
"""

from __future__ import annotations

import ast
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

from openminion import Agent

from struk.approvals import invocation_hash
from struk.grounding import Claim, Evidence, GroundingResult, extract_tool_evidence, verify_reply
from struk.routing import TriageResult
from struk.settings import Settings
from struk.tools import TENANT_TOOLS

TENANT_LABELS = {"retail": "Retail desk", "cortensor": "Cortensor"}

TENANT_PROMPTS: dict[str, str] = {
    "retail": (
        "You are Struk, the support assistant for a small demo online retailer. "
        "Use lookup_order for a specific order, get_return_policy for policy "
        "questions, and issue_refund only when the customer asks for a refund. "
        "issue_refund is approval-gated: it will be held for a human, so never "
        "claim a refund was issued. Copy order ids, amounts, dates, status words "
        "and policy numbers exactly from tool results; do not round or invent "
        "them. Answer briefly. If the request is outside order status, return "
        "policy, or refunds, say you cannot handle it and hold for a human."
    ),
    "cortensor": (
        "You are Struk, a read-only assistant for the public Cortensor inference "
        "network. Use check_network_status for gateway health, success rate and "
        "latency, and lookup_model_catalog for available model pools. Quote the "
        "observed_at time and say whether the source is live, live_partial or "
        "bundled_snapshot; never present a snapshot as live. Copy numbers and "
        "status words exactly from tool results; do not round them. If asked to "
        "change the network, read another user's data, or anything outside these "
        "two topics, say you cannot handle it and hold for a human."
    ),
}


class RuntimeFailure(RuntimeError):
    """Raised when OpenMinion cannot complete a turn."""


_FAILURE_MARKERS = (
    "exceed the remaining token budget",
    "could not safely update the task conditions",
    "closure judgment unavailable",
    "could not produce a grounded",
    "couldn't provide a grounded",
    "confirmation denied",
)

_TOOL_CALL_PATTERN = re.compile(
    r"^\s*(?:file|exec|web|shell|browser|memory|artifact|skill|mcp|tool)\.[a-zA-Z_][\w.]*\s*\(",
    re.IGNORECASE,
)


def _looks_like_runtime_failure(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _FAILURE_MARKERS)


def _looks_like_leaked_tool_call(text: str) -> bool:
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
    status: str | None = None

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "calls": self.calls,
            "cost_usd": self.cost_usd,
            "cost_is_estimate": self.cost_is_estimate,
            "source": self.source,
        }
        if self.status:
            payload["status"] = self.status
        return payload


@dataclass
class Turn:
    reply: str
    tenant: str
    status: str
    model: str
    provider: str
    run_id: str | None
    session_id: str | None
    thread_id: str | None
    run_state: str | None
    stats: dict[str, Any]
    metadata: dict[str, Any]
    phases: list[PhaseCost] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    grounding: GroundingResult = field(
        default_factory=lambda: GroundingResult(
            status="not_required", claims=[], evidence_count=0
        )
    )
    approval: dict[str, Any] | None = None
    decision: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None
    candidate_reply: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def input_tokens(self) -> int:
        if self.phases:
            return sum(int(phase.input_tokens or 0) for phase in self.phases)
        return int(self.stats.get("input_tokens", 0) or 0)

    @property
    def output_tokens(self) -> int:
        if self.phases:
            return sum(int(phase.output_tokens or 0) for phase in self.phases)
        return int(self.stats.get("output_tokens", 0) or 0)

    @property
    def llm_calls(self) -> int:
        if self.phases:
            return sum(int(phase.calls or 0) for phase in self.phases)
        return int(self.stats.get("llm_calls", 0) or 0)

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
    os.environ.setdefault("OPENMINION_HOME", str(settings.openminion_home))
    os.environ.setdefault("OPENMINION_DATA_ROOT", str(settings.openminion_data_root))


def _strip_identity_prefix(text: str) -> str:
    return re.sub(r"^\s*struk\s*:\s*", "", text, flags=re.IGNORECASE).strip()


def _normalize_reply(text: str) -> str:
    """Return the user-facing answer, unwrapping the brain's JSON envelope."""

    cleaned = _strip_identity_prefix(text)
    if cleaned.startswith("respond("):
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


def _price(settings: Settings, tokens: int, usd_per_mtok: float | None) -> float | None:
    if usd_per_mtok is None:
        return None
    return round((tokens / 1_000_000.0) * usd_per_mtok, 8)


def _answer_phase(settings: Settings, stats: dict[str, Any], model_name: str) -> PhaseCost:
    calls = int(stats.get("llm_calls", 0) or 0)
    input_tokens = int(stats.get("input_tokens", 0) or 0)
    output_tokens = int(stats.get("output_tokens", 0) or 0)
    cost = None
    if settings.input_usd_per_mtok is not None and settings.output_usd_per_mtok is not None:
        cost = round(
            (_price(settings, input_tokens, settings.input_usd_per_mtok) or 0.0)
            + (_price(settings, output_tokens, settings.output_usd_per_mtok) or 0.0),
            8,
        )
    return PhaseCost(
        name="answer",
        model=model_name,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        calls=calls,
        cost_usd=cost,
        cost_is_estimate=cost is not None,
        source="openminion.stats.aggregate",
    )


def _triage_phase(triage: TriageResult | None) -> list[PhaseCost]:
    if triage is None:
        return []
    raw = triage.phase()
    return [
        PhaseCost(
            name=str(raw.get("name") or "triage"),
            model=str(raw.get("model") or ""),
            input_tokens=int(raw.get("input_tokens") or 0),
            output_tokens=int(raw.get("output_tokens") or 0),
            calls=int(raw.get("calls") or 0),
            cost_usd=raw.get("cost_usd"),
            cost_is_estimate=bool(raw.get("cost_is_estimate")),
            source=str(raw.get("source") or "provider.usage"),
            status=str(raw.get("status") or ""),
        )
    ]


def _decision(triage: TriageResult | None, *, route: str, model: str) -> dict[str, Any]:
    verdict = triage.verdict if triage else None
    return {
        "route": route,
        "intent": verdict.intent if verdict else "unknown",
        "confidence": round(verdict.confidence, 4) if verdict else None,
        "sensitive": bool(triage.sensitive) if triage else False,
        "triage_status": triage.status if triage else "not_run",
        "triage_reason": triage.reason if triage else "",
        "triage_degraded": bool(triage.degraded) if triage else False,
        "model": model,
    }


def _hold_turn(
    *,
    settings: Settings,
    tenant: str,
    reply: str,
    reason: str,
    triage: TriageResult | None,
    route: str = "hold",
    model: str | None = None,
    approval: dict[str, Any] | None = None,
    evidence: list[Evidence] | None = None,
    grounding: GroundingResult | None = None,
    stats: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    run_id: str | None = None,
    session_id: str | None = None,
    thread_id: str | None = None,
    run_state: str | None = None,
    raw: dict[str, Any] | None = None,
    candidate_reply: str | None = None,
    status: str = "HELD",
) -> Turn:
    stats = dict(stats or {})
    metadata = dict(metadata or {})
    selected_model = model or (triage.model if triage else settings.model)
    phases = _triage_phase(triage)
    if stats:
        phases.append(_answer_phase(settings, stats, selected_model))
    return Turn(
        reply=reply,
        tenant=tenant,
        status=status,
        model=selected_model,
        provider="openminion",
        run_id=run_id,
        session_id=session_id,
        thread_id=thread_id,
        run_state=run_state,
        stats=stats,
        metadata=metadata,
        phases=phases,
        evidence=evidence or [],
        grounding=grounding
        or GroundingResult(status="not_required", claims=[], evidence_count=0),
        approval=approval,
        decision=_decision(triage, route=route, model=selected_model),
        reason=reason,
        candidate_reply=candidate_reply,
        raw=raw or {},
    )


def _approval_reply(args: dict[str, Any]) -> str:
    order_id = str(args.get("order_id") or "the order")
    amount = args.get("amount")
    try:
        amount_text = f"${float(amount):.2f}"
    except (TypeError, ValueError):
        amount_text = "the requested amount"
    return (
        f"Refund of {amount_text} for order {order_id} requires approval before "
        "it can be issued. I have held the exact action for a human; no refund "
        "has been issued."
    )


def failure_turn(
    *,
    settings: Settings,
    tenant: str,
    reason: str,
    triage: TriageResult | None = None,
) -> Turn:
    """Build an honest held turn for an unexpected runtime failure."""

    return _hold_turn(
        settings=settings,
        tenant=tenant,
        reply=(
            "I could not complete that turn reliably, so I am holding it for a "
            f"human. Runtime error: {reason}"
        ),
        reason=reason,
        triage=triage,
        route="runtime_error",
    )


def run_turn(
    *,
    settings: Settings,
    tenant: str,
    message: str,
    session_id: str,
    account_id: str,
    triage: TriageResult | None = None,
    model: str | None = None,
) -> Turn:
    """Run one real OpenMinion turn and return normalized facts."""

    if tenant not in TENANT_PROMPTS:
        raise RuntimeFailure(f"unknown tenant: {tenant}")
    if triage is not None and triage.status in {"invalid", "low_confidence"}:
        reason = triage.reason or "triage did not produce a confident in-scope verdict"
        return _hold_turn(
            settings=settings,
            tenant=tenant,
            reply=(
                "I could not classify this request confidently as an in-scope "
                "support request, so I am holding it for a human. No action was taken."
            ),
            reason=reason,
            triage=triage,
        )
    configure_environment(settings)
    selected_model = model or (
        settings.strong_model if triage is not None and triage.sensitive else settings.model
    )
    pending: list[dict[str, Any]] = []

    def approval_callback(tool_name: str, args: dict[str, Any], approval_id: str) -> bool:
        args_dict = dict(args) if isinstance(args, dict) else {"value": args}
        pending.append(
            {
                "tool_name": tool_name,
                "args": args_dict,
                "sdk_approval_id": approval_id,
                "invocation_hash": invocation_hash(tool_name, args_dict),
            }
        )
        # Deny in-loop execution. A human decision is required, and the
        # approval endpoint executes the stored invocation exactly once.
        return False

    try:
        with Agent(
            config_path=str(settings.openminion_config),
            agent_id="struk",
            instructions=TENANT_PROMPTS[tenant],
            model=selected_model,
            tools=TENANT_TOOLS[tenant],
            session_id=session_id,
        ) as agent:
            result = agent.run(
                message,
                timeout_seconds=settings.turn_timeout_seconds,
                approval_callback=approval_callback,
            )
    except Exception as exc:  # noqa: BLE001 - surfaced honestly as a held turn
        return _hold_turn(
            settings=settings,
            tenant=tenant,
            reply=(
                "I could not complete that turn reliably, so I am holding it for a "
                f"human. Runtime error: {type(exc).__name__}: {exc}"
            ),
            reason=f"{type(exc).__name__}: {exc}",
            triage=triage,
            route="runtime_error",
            model=selected_model,
        )

    metadata = dict(result.metadata)
    stats = dict(result.stats)
    evidence = extract_tool_evidence(metadata)
    reply = _normalize_reply(result.text or "")
    if not reply:
        return _hold_turn(
            settings=settings,
            tenant=tenant,
            reply="The runtime returned an empty answer, so I am holding it for a human.",
            reason="runtime returned an empty reply",
            triage=triage,
            route="runtime_error",
            model=selected_model,
            evidence=evidence,
            stats=stats,
            metadata=metadata,
            run_id=result.run_id,
            session_id=result.session_id,
            thread_id=result.thread_id,
            run_state=result.run_state,
            raw=dict(result.raw or {}),
        )

    if pending:
        proposal = pending[0]
        args = proposal["args"]
        grounding = GroundingResult(
            status="passed",
            claims=[
                Claim(
                    text=str(args.get("order_id") or "order"),
                    kind="order_id",
                    supported=True,
                    evidence_refs=[proposal["tool_name"]],
                ),
                Claim(
                    text=str(args.get("amount") or "amount"),
                    kind="number",
                    supported=True,
                    evidence_refs=[proposal["tool_name"]],
                ),
            ],
            evidence_count=len(evidence),
            reason="approval arguments match the held invocation",
        )
        return _hold_turn(
            settings=settings,
            tenant=tenant,
            reply=_approval_reply(args),
            reason="human approval required for issue_refund",
            triage=triage,
            route="approval",
            model=selected_model,
            approval=proposal,
            evidence=evidence,
            grounding=grounding,
            stats=stats,
            metadata=metadata,
            run_id=result.run_id,
            session_id=result.session_id,
            thread_id=result.thread_id,
            run_state=result.run_state,
            raw=dict(result.raw or {}),
            status="APPROVAL_REQUIRED",
        )

    if triage is not None and triage.verdict and triage.verdict.intent == "refund_request":
        return _hold_turn(
            settings=settings,
            tenant=tenant,
            reply=(
                "I can only propose a refund for a specific order and amount, and "
                "the action must be approved by a human. I did not receive a valid "
                "refund proposal, so I am holding this for a human. No refund was issued."
            ),
            reason="refund request did not produce an approval-gated action proposal",
            triage=triage,
            route="hold",
            model=selected_model,
            evidence=evidence,
            grounding=GroundingResult(
                status="not_required", claims=[], evidence_count=len(evidence)
            ),
            stats=stats,
            metadata=metadata,
            run_id=result.run_id,
            session_id=result.session_id,
            thread_id=result.thread_id,
            run_state=result.run_state,
            raw=dict(result.raw or {}),
        )

    if _looks_like_runtime_failure(reply):
        return _hold_turn(
            settings=settings,
            tenant=tenant,
            reply=(
                "The runtime could not produce a reliable grounded answer, so I am "
                "holding it for a human. " + reply
            ),
            reason=reply,
            triage=triage,
            route="runtime_error",
            model=selected_model,
            evidence=evidence,
            stats=stats,
            metadata=metadata,
            run_id=result.run_id,
            session_id=result.session_id,
            thread_id=result.thread_id,
            run_state=result.run_state,
            raw=dict(result.raw or {}),
        )
    if int(stats.get("tool_calls", 0) or 0) == 0 and _looks_like_leaked_tool_call(reply):
        return _hold_turn(
            settings=settings,
            tenant=tenant,
            reply=(
                "The model returned a tool call as text, but no tool ran. I am "
                "holding this turn instead of showing it as an answer."
            ),
            reason="leaked tool-call text with zero tool executions",
            triage=triage,
            route="runtime_error",
            model=selected_model,
            evidence=evidence,
            stats=stats,
            metadata=metadata,
            run_id=result.run_id,
            session_id=result.session_id,
            thread_id=result.thread_id,
            run_state=result.run_state,
            raw=dict(result.raw or {}),
        )

    grounding = verify_reply(reply, evidence)
    if grounding.status == "failed":
        return _hold_turn(
            settings=settings,
            tenant=tenant,
            reply=(
                "I could not verify that answer against the tool evidence from this "
                "turn, so I am holding it for a human. No unsupported claim is shown "
                "as a final answer."
            ),
            reason=grounding.reason,
            triage=triage,
            route="grounding_failed",
            model=selected_model,
            evidence=evidence,
            grounding=grounding,
            stats=stats,
            metadata=metadata,
            run_id=result.run_id,
            session_id=result.session_id,
            thread_id=result.thread_id,
            run_state=result.run_state,
            raw=dict(result.raw or {}),
            candidate_reply=reply,
        )

    status = "ESCALATED" if triage is not None and triage.sensitive else "ROUTED"
    return Turn(
        reply=reply,
        tenant=tenant,
        status=status,
        model=selected_model,
        provider="openminion",
        run_id=result.run_id,
        session_id=result.session_id,
        thread_id=result.thread_id,
        run_state=result.run_state,
        stats=stats,
        metadata=metadata,
        phases=_triage_phase(triage) + [_answer_phase(settings, stats, selected_model)],
        evidence=evidence,
        grounding=grounding,
        decision=_decision(triage, route="agent", model=selected_model),
        raw=dict(result.raw or {}),
    )
