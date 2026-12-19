"""Claim grounding against real tool evidence.

This is intentionally deterministic. It does not ask another model whether the
answer looks right; it extracts the factual tokens the answer asserts (dates,
numbers, order ids, status words) and checks each one against the tool results
OpenMinion actually returned. If a token is not present, the turn is held rather
than presented as grounded.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

STATUS_WORDS = (
    "delivered",
    "shipped",
    "processing",
    "cancelled",
    "canceled",
    "refunded",
    "issued",
    "pending",
    "incident",
    "active_capacity",
    "no_pinned_capacity",
    "maintenance",
)

_DATE_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_TIMESTAMP = re.compile(
    r"(?<!\d)(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?"
)
_DATE_MONTH = re.compile(
    r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2}),?\s+(\d{4})\b",
    re.IGNORECASE,
)
_ORDER_ID = re.compile(r"\b(?:order|#)\s*#?(\d{3,10})\b", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?%?")
_MONEY = re.compile(r"\$\s?\d[\d,]*(?:\.\d{1,2})?")


@dataclass
class Evidence:
    tool_name: str
    call_id: str
    ok: bool
    result: Any
    result_sha256: str
    source: str | None = None
    observed_at: str | None = None
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "call_id": self.call_id,
            "ok": self.ok,
            "result": self.result,
            "result_sha256": self.result_sha256,
            "source": self.source,
            "observed_at": self.observed_at,
            "error": self.error,
        }


@dataclass
class Claim:
    text: str
    kind: str
    supported: bool
    evidence_refs: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "kind": self.kind,
            "supported": self.supported,
            "evidence_refs": self.evidence_refs,
        }


@dataclass
class GroundingResult:
    status: str
    claims: list[Claim]
    evidence_count: int
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "claims": [claim.as_dict() for claim in self.claims],
            "evidence_count": self.evidence_count,
            "reason": self.reason,
        }


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _json_text(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)


def _parse_maybe_json(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                return value
    return value


def extract_tool_evidence(metadata: dict[str, Any]) -> list[Evidence]:
    raw = metadata.get("tool_calls_cumulative") or metadata.get("tool_results") or []
    if isinstance(raw, str):
        try:
            records = json.loads(raw)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw, list):
        records = raw
    else:
        return []
    evidence: list[Evidence] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        tool_name = str(record.get("tool_name") or "unknown")
        call_id = str(record.get("call_id") or "")
        ok = record.get("ok") is not False and str(record.get("status", "")).lower() not in {
            "error",
            "failed",
            "blocked",
        }
        data = record.get("data")
        payload: Any = data
        if isinstance(data, dict) and "data" in data:
            payload = data.get("data", data)
        elif isinstance(data, dict) and set(data.keys()) == {"result"}:
            payload = data.get("result")
        payload = _parse_maybe_json(payload)
        if not ok:
            payload = {"error": record.get("error") or record.get("error_code") or "tool error"}
        source = record.get("source")
        if isinstance(payload, dict) and payload.get("source") is not None:
            source = payload.get("source")
        observed_at = payload.get("observed_at") if isinstance(payload, dict) else None
        evidence.append(
            Evidence(
                tool_name=tool_name,
                call_id=call_id,
                ok=ok,
                result=payload,
                result_sha256=_sha256(_json_text(payload)),
                source=str(source) if source is not None else None,
                observed_at=str(observed_at) if observed_at is not None else None,
                error=str(record.get("error") or "") or None,
            )
        )
    return evidence


def _compact_date(year: str | int, month: str | int, day: str | int) -> str:
    return f"{int(year):04d}{int(month):02d}{int(day):02d}"


def _dates_in(text: str) -> set[str]:
    dates: set[str] = set()
    for year, month, day in _DATE_ISO.findall(text):
        dates.add(_compact_date(year, month, day))
    for month_name, day, year in _DATE_MONTH.findall(text):
        month = MONTHS.get(month_name.lower())
        if month:
            dates.add(_compact_date(year, month, day))
    return dates


def _number_norm(value: str) -> str | None:
    cleaned = value.replace(",", "").replace("$", "").replace("%", "").strip()
    if not cleaned:
        return None
    try:
        number = Decimal(cleaned)
    except InvalidOperation:
        return None
    if number == number.to_integral_value():
        return str(int(number))
    return format(number.normalize(), "f")


def _numbers_in(text: str) -> set[str]:
    values: set[str] = set()
    for match in _NUMBER.findall(text):
        normalized = _number_norm(match)
        if normalized is not None:
            values.add(normalized)
    for match in _MONEY.findall(text):
        normalized = _number_norm(match)
        if normalized is not None:
            values.add(normalized)
    return values


def _with_timestamp_parts(text: str) -> str:
    """Expose ISO timestamp components as plain tokens.

    Models routinely quote an ``observed_at`` value with fractional seconds
    dropped (for example ``00:21:36`` for ``...T00:21:36.960107+00:00``). The
    raw JSON string hides those pieces next to punctuation and digits, so add
    an unambiguous plain-text echo of each timestamp's date and time parts.
    """

    extras: list[str] = []
    for match in _TIMESTAMP.finditer(text):
        year, month, day, hour, minute, second, _fraction = match.groups()
        extras.append(f"{int(year):04d}-{month}-{day}")
        pieces = [str(int(part)) for part in (hour, minute, second) if part is not None]
        if pieces:
            extras.append(" ".join(pieces))
    if not extras:
        return text
    return text + "\n" + "\n".join(extras)


def _evidence_corpus(evidence: list[Evidence]) -> str:
    parts = [evidence_item.tool_name for evidence_item in evidence]
    parts.extend(_with_timestamp_parts(_json_text(evidence_item.result)) for evidence_item in evidence)
    return "\n".join(parts).lower()


def _evidence_refs(
    evidence: list[Evidence], *, number: str | None = None, date: str | None = None, word: str | None = None
) -> list[str]:
    refs: list[str] = []
    for item in evidence:
        text = _with_timestamp_parts(_json_text(item.result)).lower()
        matched = False
        if number is not None:
            matched = number in _numbers_in(text)
        if date is not None:
            matched = matched or date in _dates_in(text)
        if word is not None:
            matched = matched or word in text
        if matched:
            refs.append(item.tool_name)
    return sorted(set(refs))


def verify_reply(reply: str, evidence: list[Evidence]) -> GroundingResult:
    if not evidence:
        numbers = _numbers_in(reply)
        dates = _dates_in(reply)
        if numbers or dates:
            return GroundingResult(
                status="failed",
                claims=[
                    Claim(text=str(value), kind="number", supported=False)
                    for value in sorted(numbers)
                ]
                + [
                    Claim(text=str(value), kind="date", supported=False)
                    for value in sorted(dates)
                ],
                evidence_count=0,
                reason="the answer makes factual claims but no tool result is present",
            )
        return GroundingResult(
            status="not_required",
            claims=[],
            evidence_count=0,
            reason="no factual claims and no tool evidence",
        )

    corpus = _evidence_corpus(evidence)
    claims: list[Claim] = []
    seen: set[tuple[str, str]] = set()

    for date in sorted(_dates_in(reply)):
        key = ("date", date)
        if key in seen:
            continue
        seen.add(key)
        supported = date in _dates_in(corpus)
        claims.append(
            Claim(
                text=date,
                kind="date",
                supported=supported,
                evidence_refs=_evidence_refs(evidence, date=date),
            )
        )

    for number in sorted(_numbers_in(_DATE_ISO.sub(" ", _DATE_MONTH.sub(" ", reply)))):
        key = ("number", number)
        if key in seen:
            continue
        seen.add(key)
        supported = number in _numbers_in(corpus)
        claims.append(
            Claim(
                text=number,
                kind="number",
                supported=supported,
                evidence_refs=_evidence_refs(evidence, number=number),
            )
        )

    for match in _ORDER_ID.findall(reply):
        order_id = _number_norm(match) or match
        key = ("order_id", order_id)
        if key in seen:
            continue
        seen.add(key)
        supported = order_id in _numbers_in(corpus)
        claims.append(
            Claim(
                text=order_id,
                kind="order_id",
                supported=supported,
                evidence_refs=_evidence_refs(evidence, number=order_id),
            )
        )

    lowered = reply.lower()
    for word in STATUS_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", lowered):
            key = ("status", word)
            if key in seen:
                continue
            seen.add(key)
            supported = word in corpus
            claims.append(
                Claim(
                    text=word,
                    kind="status",
                    supported=supported,
                    evidence_refs=_evidence_refs(evidence, word=word),
                )
            )

    unsupported = [claim for claim in claims if not claim.supported]
    if unsupported:
        return GroundingResult(
            status="failed",
            claims=claims,
            evidence_count=len(evidence),
            reason="unsupported claim: " + ", ".join(claim.text for claim in unsupported[:5]),
        )
    return GroundingResult(
        status="passed",
        claims=claims,
        evidence_count=len(evidence),
        reason="every extracted factual claim appears in the tool results",
    )
