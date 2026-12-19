# Findings ledger (OpenMinion building blocks)

Scoring values building-block findings at 25%. Rule: every entry has evidence (command, output, version, date) stored/linked; reproduce before final claim; distinguish upstream-known from ours. All OpenMinion facts below are on 0.1.26 unless stated.

## A. Reproduced during research / Day 1

| ID | Issue | Upstream status | Evidence | Project status |
|---|---|---|---|---|
| F1 | **#719** first turn `"hello"` fails with unsafe task-condition update | open at research | research session notes | reproduced at research; Day 1 flow passed with envelope unwrap; keep as upstream-known, not a new fix |
| F2 | **#1074** ~11k-token fixed brain prompt per turn; one-line turn retried 7–9× in field | open | research + Day 1 runs (`docs/evidence/day1/`) | measured locally; feeds F5 cost analysis |
| F3 | **#618** state DBs created 0644 world-readable | open at research | observed locally in research | project locks dirs 0700/DB 0600; not upstream-fixed by us |
| F4 | **#603** in-process fallback after daemon turn session ownership error | open | research | not hit by our Agent path; documented |
| F7 | **Profile display name breaks resolution.** `agents.struk.name="Struk"` + `Agent(agent_id="struk")` → `UnknownProfileError`; ingress passes `agent_profile.name` as id. | reproduced; not in #1228 | research command/output; committed config keeps lowercase | workaround in config; documented |
| F8 | **Freshness verifier ignores dated evidence inside JSON-string tool payloads.** `_contains_dated_evidence()` only recursed dict/list/tuple; `data: '{"observed_at": ...}'` failed exact-date freshness. | **issue #1227 + PR #1228** (OPEN, base `dev`, commit `cfa708cb6`) | failed live run `docs/evidence/day2/live_day2_summary_run1.json`; patch + test output + issue/PR JSON in `docs/evidence/upstream/` | **fixed on our side** by dict tools + top-level `observed_at`; upstream fix submitted with 2 regression tests (18 pass) |
| F9 | **Leaked tool invocation as final answer.** With tools disabled + prior session context, reply was `file.list(path=".")` with 0 tool calls. | upstream-known pattern; guard ours | Day 1 smoke notes | runtime guard holds such replies |
| F10 | **Default tool surface cost blow-up.** No explicit tool list produced 89,821 input tokens / 12 calls / 10 tool calls + budget refusal; explicit `tools=[]` 4,628 tokens / 3 calls. | usage finding | `docs/evidence/day1/` | always pass explicit `tools=[...]` |
| F11 | **Grounding must normalize ISO timestamps.** Deterministic claim check initially flagged valid times from `observed_at` fractional timestamps as unsupported. | ours (not upstream) | test `test_grounding_matches_iso_timestamp_date_and_time_parts` | fixed; date matches `_DATE_ISO`, time parts match timestamp |

## B. New measured finding (ours): F5 — "cheap routing" overhead on OpenMinion

Mechanism: each OpenMinion call pays a large fixed prompt; triage + answer + verifier multiplies it.
Measured on 2026-12-17 (fresh account/run, Gemini `gemini-3.1-flash-lite-preview`, OpenMinion 0.1.26):
- Retail order lookup: **13,226 input / 418 output tokens, 6 LLM calls** (includes structured triage, agent turn with tool, verifier/grounding passes).
- Refund proposal (held): **6,606 in / 318 out, 4 calls**.
- Cortensor status (live fetch): **12,966 in / 815 out, 6 calls**.
- Day 1 baseline hello with `tools=[]`: **4,628 in / 123 out, 3 calls**; research raw `"hello"` without explicit tools: **11,051 in / 104 out / 1 call**.
Honest caveat: single provider/session state; token counts vary with prompts/tools/history; prices unavailable in provider response so currency costs are marked unpriced. Deliverable: `internal/WHAT_WE_LEARNED.md` + routing-cost table; raw summaries in `docs/evidence/day2/`.

## C. Architectural gap → upstream issue + PR (ours): F6

OpenMinion `identity/` has no signing primitives; approvals use plain `stable_invocation_hash`; artifacts are unsigned. Approval binding is sound locally (#642) but not third-party verifiable.
Our answer: receipt v1 over RFC 8785 JCS with SHA-256 Merkle root + hybrid Ed25519 + ML-DSA-65 signatures, public `keys.json`, offline verify CLI/API, tamper detection.
Day 4 done: filed issue https://github.com/openminion/openminion/issues/1227 and fix PR https://github.com/openminion/openminion/pull/1228 for freshness JSON-string parsing (F8) with tests (18 passed in `test_freshness_routing.py`); evidence in `docs/evidence/upstream/`. F6/F7 documented in public docs as related findings.

## D. Verified upstream context (not ours; cite only if used)

#1031 stalled session locking; #1021 closure judgment as text; #602 truncated/safety output normal stop; #328 judge replaced correct tool answer; #478 freshness guard passes stale memory; #642 approval binding works; #678 destructive gate dead code; #384/#622/#780 no-op success. Portal reliability: 2026-12-17 live snapshot showed 638 requests, 46.87% success, p50 23.5s, p95 436.7s, state incident — point-in-time, dated.

## E. Evidence convention

`docs/evidence/<day>/`: summaries JSON, raw receipts, console logs, screenshots, failed runs preserved. `internal/` links to them. Never edit raw outputs; append dated runs.
