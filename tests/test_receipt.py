from __future__ import annotations

from struk.receipt import account_ref, build_receipt_v0
from struk.runtime import PhaseCost, Turn


def _turn() -> Turn:
    return Turn(
        reply="Order 1042 was delivered.",
        tenant="retail",
        model="gemini-test",
        provider="openai",
        run_id="run-1",
        session_id="session-1",
        thread_id="thread-1",
        run_state="completed",
        stats={
            "input_tokens": 11051,
            "output_tokens": 104,
            "cache_read_tokens": 0,
            "llm_calls": 1,
            "tool_calls": 0,
            "duration_ms": 23523,
        },
        metadata={"model": "gemini-test", "llm_call_counts_by_purpose": '{"entry": 1}'},
        phases=[
            PhaseCost(
                name="answer",
                model="gemini-test",
                input_tokens=11051,
                output_tokens=104,
                calls=1,
                cost_usd=None,
                cost_is_estimate=False,
                source="openminion.stats.aggregate",
            )
        ],
    )


def test_receipt_is_runtime_derived_and_never_contains_raw_message() -> None:
    receipt = build_receipt_v0(account_id="acct-123", message="Where is order 1042?", turn=_turn())
    assert receipt["version"] == "struk.receipt/0"
    assert receipt["run"]["run_id"] == "run-1"
    assert receipt["usage"]["input_tokens"] == 11051
    assert receipt["request"]["message_chars"] == 20
    assert "Where is order" not in str(receipt)
    assert receipt["answer"]["sha256"]
    assert receipt["integrity"]["status"] == "unsigned"
    assert receipt["llm_call_counts_by_purpose"] == {"entry": 1}


def test_account_ref_is_pseudonymous_and_stable() -> None:
    first = account_ref("acct-123")
    second = account_ref("acct-123")
    other = account_ref("acct-456")
    assert first == second
    assert first != other
    assert first.startswith("acct_")
    assert len(first) == len("acct_") + 24
