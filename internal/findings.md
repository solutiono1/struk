# Findings ledger (OpenMinion building blocks)

Scoring values building-block findings at 25%. Rule: every entry has evidence (command, output, version, date) stored/linked; reproduce before final claim; distinguish upstream-known from ours. Re-run checks on OpenMinion 0.1.26 in this project's env before citing.

## A. Reproduced locally during research (must re-capture in project evidence script)

| ID | Issue | Status upstream | Evidence recorded | Project status |
|---|---|---|---|---|
| F1 | **#719** first turn `"hello"` fails with "I could not safely update the task conditions…" | open at research | observed live on first hello run | re-test Day 1 and store output |
| F2 | **#1074** `"hello"` → **11,054 input tokens / 1 call**; one-line turn ≈45 KB prompt, retried 7–9× in field | open | measured locally | re-measure Day 1, then build routing-cost table Day 2 |
| F3 | **#618** state DBs created **0644 world-readable** | open ~6 weeks at research | observed locally | verify fresh project-local dir; we lock ours to 0700/0600 |
| F4 | **#603** in-process fallback after daemon turn → `Session 'cli-run' belongs to target 'cli-user', not 'api-user'` | open (#603 / related #574/#578) | observed locally during research | test whether our Agent usage path hits it; document workaround |

### Day 1 additions (2026-12-15, 0.1.26)

| ID | Finding | Evidence | Status |
|---|---|---|---|
| F7 | **Agent profile display name breaks resolution.** `agents.struk.name="Struk"` + `Agent(agent_id="struk")` → `UnknownProfileError: Unknown agent profile 'Struk'`; `services/runtime/ingress/requests.py` uses `agent_profile.name` as the id. | command/output captured in session; reproduce in a small script using our committed config with name changed. | confirmed; candidate upstream issue + tiny PR |
| F8 | **Freshness verifier rejects valid tool evidence.** `lookup_order` returned `delivered_on: 2026-12-10`; runtime refused with "Missing exact-date evidence…" because only keys in `_DATED_EVIDENCE_KEYS` are accepted. | tool run output; code path `modules/brain/runtime/verification/policy.py` `_DATED_EVIDENCE_KEYS` / `_contains_dated_evidence`. | confirmed; workaround `observed_at`; likely linked to #478 |
| F9 | **Leaked tool invocation as final answer.** With tools disabled and prior session context, reply was `file.list(path=".")` and stats showed 0 tool calls; without validation this would be shown as an answer. | observed in smoke attempt; runtime guard added. | confirmed; guard in `struk/runtime.py` |
| F10 | **Tool surface cost blow-up.** No explicit tool list + prompt that triggers tool use produced 89,821 input tokens / 12 calls / 10 tool calls and a token-budget refusal; explicit `tools=[]` reduced a hello turn to 4,628 tokens / 3 calls. | `docs/evidence/day1/` + session outputs. | confirmed; feeds F5 cost table |

## B. New finding to measure and publish (ours)

**F5 — "Cheap routing" can cost more than one strong call on OpenMinion.**
- Mechanism: fixed ~11k-token brain prompt per OpenMinion call; classifier/triage + answer + verifier each pay it.
- Experiment (Day 2): same retail questions through (a) one strong Agent call, (b) cheap triage + cheap answer + cheap verifier, (c) our routed flow. Record input/output tokens per phase from runtime stats, calls, latency, computed cost at a published price table (labelled est.).
- Deliverable: `docs/WHAT_WE_LEARNED.md` table + raw JSON evidence in repo (`docs/evidence/`).
- Honest caveat: single-provider token counts; provider price assumptions stated.

## C. Architectural gap → upstream issue + PR (ours)

**F6 — OpenMinion `identity/` has no signing primitives; approvals and artifacts are not externally verifiable.**
- Code locations (0.1.26): `src/openminion/modules/identity/` has no sign/verify/key code; approval binding uses plain `stable_invocation_hash` in `src/openminion/modules/policy/runtime/service.py` (lines ~950); artifacts/storage carry no signatures.
- Implication: approval binding is sound **locally** (#642) but a third party cannot prove an approval happened or that evidence is unmodified. Symmetric HMAC would force verifier to hold producer secret → not third-party verifiable.
- Our answer: hybrid Ed25519 + ML-DSA-65 receipt over SHA-256 Merkle root, offline verifier.
- Upstream proposal: small signed-artifact/attestation helper module + docs (Day 4). Check existing issues/PRs for duplicates before filing; link findings in submission.

## D. Other verified issue context (not ours; cite only if used)

- #1031 failed first turn (0 completed turns) locks session_id to failed agent, blocking failover.
- #1021 "closure judgment unavailable" surfaced as `result.text` instead of typed run state.
- #602 truncated/safety-filtered answer reported normal stop.
- #328 built-in judge replaced correct tool-grounded answer with refusal.
- #478 freshness guard passes stale memory as live evidence.
- #642 approval binding (exact invocation hash, allow_once/deny, durable events) works — the SDK's best asset.
- #678 destructive-action gate dead code (research).
- #384/#622/#780 features no-op reporting success (research).

## E. Cortensor ecosystem finding (documented, not an upstream bug we can fix — engine closed source)

- Hosted Portal `/public/stats/summary` on 2026-12-14: 24h 487 requests, 219 ok, 268 failed (**45% success**), p50 17.7 s, p95 **436.6 s**, state "incident"; gateway `/health`: 11 sessions capacity 1 each, `oss-120b` 0 capacity; `/v1/models` → 401 without key. Engine closed source (4 public repos). Implication: any agent demo on Portal under concurrency is unreliable; receipt layer should be provider-agnostic. Include measured snapshot + timestamps; refresh before submission.

## F. Evidence storage convention

`docs/evidence/<finding>/` with: `README.md` (what/command/date/version), raw stdout/stderr, JSON/token stats. `internal/` links to them. Never edit raw outputs; append new dated runs.
