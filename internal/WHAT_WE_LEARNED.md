# What We Learned

Notes from building Struk on OpenMinion 0.1.26 for Cortensor Hackathon #5. All numbers are dated measurements or labelled research observations; raw evidence is under `docs/evidence/`.

## 1. The fixed prompt is the cost centre, not the "cheap" model

OpenMinion sends a large structured brain prompt on every model call. When you add triage, tool loops, and a verification pass, you pay that overhead per call. "Use the cheap model for triage" can therefore add cost even when the per-token price is low.

Measured on 2026-12-17, fresh account/run, `gemini-3.1-flash-lite-preview`, OpenMinion 0.1.26 (raw: `docs/evidence/day2/live_day2_summary.json`, `docs/evidence/day1/live_chat.txt`):

| Flow | Phase breakdown (input / output tokens, LLM calls) | Total tokens | Total calls | Currency cost |
|---|---|---|---|---|
| Day 1 hello, `tools=[]` | answer/verify: 4,628 / 123, 3 calls | 4,751 | 3 | unpriced (`null`) |
| Retail order 1042 (tool lookup + grounding) | triage 277 / 50 (1); answer+verify 12,949 / 368 (5) | 13,644 | 6 | unpriced |
| Refund proposal (held for approval) | triage 288 / 48 (1); answer/approval 6,318 / 270 (3) | 6,924 | 4 | unpriced |
| Cortensor live status answer | triage 287 / 51 (1); answer+verify 12,679 / 764 (5) | 13,781 | 6 | unpriced |
| Out-of-scope request (held at triage) | triage 277 / 54 (1); no OpenMinion agent call | 331 | 1 | unpriced |
| Normalized repeat question (cache hit) | none | 0 | 0 | unpriced/zero usage |
| Research observation: raw `"hello"` with no explicit tool list | 11,051 / 104, 1 call | 11,155 | 1 | not separately priced |
| Research observation: default tool surface + tool-triggering prompt | 89,821 input / 12 calls / 10 tool calls before budget refusal | — | 12 | not separately priced |

**How to read cost:** provider responses in our run exposed token counts, not billing. Struk records `cost_usd: null` / "unpriced" unless a price table is configured — it never fills in invented prices. For any per-million-token prices `(P_in, P_out)`, the measured currency estimate is `input_tokens/1e6 * P_in + output_tokens/1e6 * P_out`; use the token columns directly, and note that input tokens dominate here.

**Takeaways**
- Always pass an explicit `tools=[...]`. The default tool surface can explode prompt size (we observed a budget refusal at 12 calls with 10 tool calls).
- Route with a tiny direct JSON call (we use Pydantic `TriageVerdict` over `httpx`) and account for its tokens separately; fail-safe to hold or degrade when it is unavailable.
- Exact-match cache hits genuinely cost 0 model calls and survive restart in SQLite.
- Out-of-scope holds are cheap when triage catches them (277 input tokens, no agent turn), but still not free.
- These are single-provider, small-sample numbers. Prompt overhead varies with tool schemas, session history, and retries; do not read them as universal constants.

## 2. Tool result shape matters to the SDK's freshness guard

Our first tools returned `json.dumps({...})` strings. In a live run, OpenMinion refused a date-bearing order answer:

> `Missing exact-date evidence for an exact-date freshness answer.`

The freshness verifier's `_contains_dated_evidence()` looked for keys such as `observed_at` but only recursed through dict/list/tuple — it did not parse a JSON string. Switching our tools to return plain dicts with top-level `observed_at` and `source` made the guard pass consistently.

We kept the failed pre-fix run (`docs/evidence/day2/live_day2_summary_run1.json`) next to the post-fix run (`docs/evidence/day2/live_day2_summary.json`) rather than deleting it. We also filed upstream **issue #1227** and **PR #1228** with a small fix: parse JSON-object/array strings in `_contains_dated_evidence`, ignore plain text/malformed JSON, with regression tests.

**Lesson:** when a guard fails, see whether the runtime or the adapter is wrong. The workaround was local; the upstream fix makes the contract independent of adapter serialization.

## 3. A 0-tool-call reply is not automatically an answer

With tools disabled but prior tool context in the session, the model once returned `file.list(path=".")` as final prose while stats showed 0 tool calls. Without a guard the UI would have displayed that as a support answer. Struk detects known leaked tool-call shapes and holds the turn with an honest receipt.

## 4. Approval binding is strong; external verifiability is missing

OpenMinion's action policy and approval callback are its best primitives: we register `issue_refund` as `WRITE_SAFE`, intercept the callback, store the exact invocation arguments, and deny in-loop execution. A human approval endpoint executes those stored arguments idempotently (one refund row; replay returns the same refund).

What the SDK does not give you is a way for a third party to verify that an approval happened or that a receipt/artifact was unmodified. Its `identity/` layer has no signing primitives and `stable_invocation_hash` is a binding id, not an attestation. We built that layer ourselves:

- Receipt sections → RFC 8785 JCS → SHA-256 Merkle root → Ed25519 + ML-DSA-65 signatures.
- Public `keys.json`; offline verifier recomputes root and checks both signatures; tampering breaks the root and both signatures.
- PQC is used honestly as a **receipt seal** only. It says nothing about model truthfulness, transport security, or on-chain cryptography.

**Lesson:** do not confuse "the runtime recorded it" with "an outsider can verify it". Hash + signature + public manifest + offline verify is the bridge. Using one backend to sign and verify ML-DSA is not a cross-implementation check; we added an independent PQClean/liboqs verification path (`scripts/mldsa_crosscheck.py`) while keeping signing on OpenSSL, and we say exactly that.

## 5. Deterministic grounding needs timestamp discipline

Our deterministic claim checker initially treated valid clock times extracted from ISO `observed_at` values as unsupported numbers. Normalizing date and time parts (including fractional seconds) fixed it and is now a regression test. Deterministic checks are cheap and explainable, but they only prove that claims match recorded evidence — not that the evidence is true.

## 6. Grounding is not a substitute for scope control

Triage routes out-of-scope intents (`Do my taxes`) to `HELD` before any OpenMinion agent turn. Combined with tenant intent allowlists and a confidence threshold, this avoids paying for an agent turn and avoids an invented answer. If triage transport fails, the runtime degrades to the agent loop instead of blocking everything; the guard is not a single point of failure.

## 7. Cortensor Portal is unreliable as a live dependency (dated snapshot)

Measured via the public endpoints on 2026-12-17 (`check_network_status · live` inside the passing smoke run):

- gateway status `ok`, but state `incident` ("Partial service disruption");
- last 24h: 638 requests, 299 completed, 339 failed = **46.87% success**;
- latency: p50 **23.516 s**, p95 **436.66 s**;
- 11 tracked sessions: gemma4 4, oss-20b 5, qwen 2, oss-120b 0; environment `prod`, maintenance off.

Earlier research (2026-12-14) showed the same pattern and a 401 on `/v1/models` without a key. These are point-in-time observations, not a permanent claim. Struk therefore makes Cortensor tenant tools read public status endpoints and fall back to a **timestamped bundled snapshot clearly labelled `bundled_snapshot`** if live calls fail. We do not pretend a snapshot is live, and we do not depend on hosted Portal inference for the demo.

## 8. Ops lessons that are easy to miss

- Profile `name` must match the config key passed as `agent_id` (`struk`); a display name like `Struk` triggers `UnknownProfileError`.
- Gemini can return HTTP 429 after rapid calls; the live smoke paces turns and retries only retryable held responses up to four attempts, recording attempts so a retry cannot masquerade as a first-try success.
- Provider costs are unknown in stats here, so the ledger shows unpriced rather than `$0.00` claims (computed zero cost appears only because no price table is set).
- Self-host fonts and bundle assets so "the only third-party browser script is Google Identity Services" is literally true.
- Local state directories and DB files should be locked to `0700`/`0600`; upstream issue #618 about world-readable SDK state DBs is a reminder not to rely on defaults.
- Keep failed runs. They are the most convincing evidence that the passing run means something.

## 9. Shared hosted state finds what single-account tests miss

Every local test and smoke ran in a fresh SQLite file with one account, so refund idempotency passed every time. On the hosted deployment, a second account approving the same refund arguments (same order, same amount) hit `UNIQUE constraint failed: refunds.idempotency_key`: the lookup was scoped by account, but the table constraint was global. The fix is `UNIQUE(account_id, idempotency_key)` plus an automatic table rebuild in `init_db` so existing volumes migrate, and two regression tests (two accounts can each refund the same order; an old-schema database migrates). Lesson: test idempotency with two accounts, not two requests from one.

Costs also changed here: the ledger used to show "unpriced" unless env vars were set. It now ships list-price estimates for the known demo model (`$0.25`/1M input, `$1.50`/1M output for `gemini-3.1-flash-lite-preview`), marks them `est.`, and lets env vars override them. Estimates are still not billing data.
