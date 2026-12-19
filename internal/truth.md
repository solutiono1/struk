# Truth register — verified facts, decisions, and boundaries

Last consolidated: 2026-12-15 (Day 1 start). Anything marked "as measured" was observed in this session; re-verify before final submission if it matters to a claim.

## 1. Hackathon (Cortensor Hackathon #5)

- DoraHacks 2418; kickoff 2026-10-16; **deadline 2026-12-19 07:59 UTC** (corrected 2026-12-19 03:25 UTC from the live DoraHacks page: https://dorahacks.io/hackathon/2418 — the earlier internal `2026-12-18` date was wrong by one day); prize pool **$1,150** (vs $3,000 for #4); 50% paid as one-month-locked staking; ~489 hackers listed; evaluation/winner announcement TBD; Portal and Gemma4 access coordination TBD.
- Submission must use **OpenMinion 0.1 Python SDK** as a meaningful part of the runtime; require README, **Building Blocks Tested**, **What We Learned**, demo video (1–5 min, real model-backed run); bonus for bug report + substantive fix PR.
- Scoring: working functionality 25% · SDK usage 20% · reproducibility/demo 20% · **building-block findings 25%** · Cortensor relevance 10%.
- Screening rejects: prompt-only apps, scripted execution, insufficient evidence, workflows that bypass the required runtime. Historically 115 submissions / ~19% passed screening.
- Portal/router use is optional/encouraged; hosted Portal is degraded and has no access key here (see §5).

## 2. Locked product decisions (2026-12-15)

- **Name:** **Struk** (Indonesian for a receipt slip; short, product-like, matches the paper-receipt UI metaphor). Runner-up was Sanad (Arabic: document/credential). Repo: `solutiono1/struk` (user creates it).
- **Demo order:** **retail tenant first**, Cortensor tenant second (read-only). Both tenants fully built. Default UI tenant = retail.
- **Pitch:** *Struk — an AI support agent that answers, acts, holds, and proves.* Cortensor sells cheap inference; businesses won't buy it without receipts. We built the receipt layer and the reference app.
- **Merged product (Path A + Path B):** routing ledger UX + verification engine. Differentiation from Cortensor Guard / Router Sentinel / consensus verifiers: claim-level grounding to specific tool results; receipt derived from runtime stats, hashed and hybrid-signed, verifiable offline by a third party; approval-gated write with idempotency; per-phase cost attribution that exposes the real cost of "cheap" routing.
- **Runtime:** OpenMinion 0.1.x Python SDK. Backend: **FastAPI**, same routes as the old Express app (`/api/chat`, `/api/usage`, `/api/health`, `/api/auth/verify`) so `public/index.html` is largely reused. Node/Express dropped. BTL gateway dropped (keep design, not vendor).
- **Model path:** Gemini via OpenMinion `openai` provider pointed at `https://generativelanguage.googleapis.com/v1beta/openai`, model **`gemini-3.1-flash-lite-preview`** (verified with tool calling; ~10–25 s/turn). Earlier `gemini-3.5-flash-lite` note was superseded; `gemini-3.5-flash` timed out (>90 s) in research. Provider must remain switchable by env/config (Cortensor Portal as a one-env-var switch if key exists).
- **Tenants:** `retail` (tools: `lookup_order` READ_ONLY, `get_return_policy` READ_ONLY, `issue_refund` WRITE_SAFE approval-gated with idempotency key) and `cortensor` (read-only: `check_network_status` from `api.cortensor.app/health` + `/public/stats/summary` with timeout and timestamped bundled snapshot fallback; `lookup_model_catalog` static snapshot). Out-of-scope asks → hold/escalate, never a fabricated action. No fake write tool for Cortensor tenant.
- **Auth:** Google sign-in only, one Google account = one isolated user account (conversations, ledger, cache namespace, receipts). No bypass flag in app code; tests mock the Google verifier. Consent on first sign-in.
- **PQC scope (honest terms only):** canonicalize receipt (RFC 8785 JCS) → SHA-256 Merkle root over evidence items → hybrid **Ed25519 + ML-DSA-65** signatures (both must verify) → key manifest with IDs/rotation → offline `verify` CLI → OpenSSL cross-check. No on-chain anchor required (stretch only and never called PQC); no PQ transport/chain/“quantum-safe AI” claims.
- **Compliance:** the 10 items in `compliance.md` are in scope (2 are N/A and documented as such).
- **License:** Apache-2.0 (intended; add LICENSE file before public push).
- **Author/contributor:** only the user `Solution <solutionkanu206128@gmail.com>` / GitHub `solutiono1`. No AI co-authors. See `agents/claude.md`.

## 3. Origin repo — `solutiono1/receipts` (user's own prior build)

- Created 2026-07-04, last push 2026-07-05; for BTL Runtime Hackathon (Jul 3–5 2026). No LICENSE, no tests.
- Files: `server.js` (~18 KB Express), `public/index.html` (~31 KB, 915 lines vanilla JS), `README.md`, `package.json`, `.env.example`.
- **Worth keeping:** receipt/ledger metaphor; per-answer model/cache/escalation/hold/cost; fail-safe orientation (unparseable classification → sensitive; critic non-yes → hold; discarded work still costed); real pricing labelled `est.` where estimated; finished ledger UI (sign-in gate, clock, tear animation, ledger panel, mascot, quick prompts).
- **Weaknesses to fix (all in scope):** no tools (chat wrapper only); receipt not hashable/signed/replayable; in-memory `Map` cache; one-word classifier with no confidence; display-only keyword lists; zero tests / no typed contracts.
- UI routes it calls today: `POST /api/auth/verify`, `POST /api/chat`, `GET /api/usage`; response fields read by UI include `reply, model, status, cost, costIsEstimate, routingCost, generationCost, generationCostIsEstimate, criticCost, reason`. Statuses used: `ROUTED`, `ESCALATED`, `HELD`, `CACHE_HIT`, `CACHE_HIT_ESCALATED`.

## 4. OpenMinion environment and verified findings

- Installed checkout `/home/solution/openminion` (v0.1.26, Apache-2.0); working venv `/home/solution/openminion/.venv` (Python 3.12.16, `openminion` imports, `Agent` imports). Config at `/home/solution/openminion/.openminion/agents.json` (provider `openai` → Gemini base_url).
- Working Gemini key stored in `/home/solution/.config/watch/.env` (`GEMINI_API_KEY`, prefix `AQ.Ab8`); `OPENAI_API_KEY` there has no credits. Never commit keys.
- `Agent` API confirmed from source: `Agent(instructions=..., config_path=..., agent_id=..., model=..., tools=[...], forced_tools=[...], session_id=..., output_type=...)`; `agent.run(message, session_id=..., timeout_seconds=..., approval_callback=...)`; `AgentRunResult` has `text, output, raw, run_id, run_state, session_id, id, metadata, stats, thread_id`. `@tool(min_scope="READ_ONLY", idempotent=True)` decorator exists.
- Reproduced locally during research (recorded; re-confirm in Day 1 tests/runs before citing as current):
  - **#719** first-turn `task_update` failure: "I could not safely update the task conditions…" on `"hello"`.
  - **#1074** `"hello"` consumed **11,054 input tokens** in one call; upstream: one-line turn ≈45 KB (~11k-token) prompt, retried 7–9×.
  - **#618** state DBs created **0644 world-readable**.
  - **#603** in-process fallback after daemon turn fails with `Session 'cli-run' belongs to target 'cli-user', not 'api-user'`.
- Other verified issue facts (from repo issue search): #1031 stalled session locking, #1021 "closure judgment unavailable" as text, #602 truncated/safety output reported normal, #328 judge replaced correct tool-grounded answer with refusal, #478 freshness guard passes stale memory as evidence, #642 approval binding itself works (exact invocation hash, allow_once/deny, durable events).
- Architecture gap (issue/PR target): `src/openminion/modules/identity/` has **no signing primitives**; approvals bind via plain `stable_invocation_hash` (`policy/runtime/service.py`); artifacts are unsigned → locally sound, externally unverifiable.
- New finding candidate: fixed ~11k-token brain prompt means “cheap routing” (classifier + answer + verifier calls) can cost **more** than a single strong call on OpenMinion. Publish measured table from our own runs.
- Repo scale facts: ~2,378 of ~2,700 commits by `wireindevice`; 256 open issues at research time; releases ~2×/week (0.1.12→0.1.26 in six weeks).

### 4.1 Day 1 measurements (2026-12-15, OpenMinion 0.1.26, Python 3.12.16)

- Working model id in the committed config: **`gemini-3.1-flash-lite-preview`** via provider `openai` → `https://generativelanguage.googleapis.com/v1beta/openai`. A real API turn through `TestClient` returned HTTP 200, status ROUTED, reply `Hello, how can I help you today?`, **4,628 input tokens / 123 output tokens / 3 llm calls / 0 tool calls**, receipt issued. Raw evidence: `docs/evidence/day1/live_chat.txt`.
- Earlier direct `"hello"` run with no explicit tool list: **11,051 input tokens / 104 output / 1 call / 27.5 s** (matches #1074's ~11k scale). Token counts vary with tool schema/context; do not present one number as universal. A separate attempt with the default tool surface enabled produced **89,821 input tokens / 12 llm calls / 10 tool calls** and the runtime's "exceed the remaining token budget" message. With `tools=[]` explicitly, tool calls stop and the envelope becomes `respond(answer="...")` or `{task_update, respond: {answer}}`; our runtime unwraps it.
- **Profile-name gotcha (new, observed):** setting `agents.struk.name = "Struk"` and calling `Agent(agent_id="struk")` fails with `UnknownProfileError: Unknown agent profile 'Struk'. Valid profiles: 'struk'`. Code path: `services/runtime/ingress/requests.py` resolves `agent_profile.name` and passes it back as `agent_id`. Workaround: keep profile `name` identical to the config key (`struk`), display brand separately. Candidate upstream bug/finding F7.
- **Freshness guard blocks valid tool answers (new, observed):** a read-only `lookup_order` tool returned `{"order_id":"1042","status":"delivered","delivered_on":"2026-12-10"}`; the runtime still refused with "Missing exact-date evidence for an exact-date freshness answer." The guard only accepts date keys `current_datetime, date, evidence_date, observed_at, published_at, query_time, retrieved_at, utc` (see `modules/brain/runtime/verification/policy.py`). Fix for tools: include `observed_at` (ISO timestamp) in every tool result. This is #478-adjacent and a real demo reliability finding. Candidate F8.
- **Leaked tool-call text:** with tools disabled, a session with prior tool/plan context returned `file.list(path=".")` as the "answer" with 0 tool calls. We now detect known tool-call shapes and hold the turn rather than displaying it. General lesson: a 0-tool-call reply is not automatically a valid answer. Candidate F9.
- **Session history matters:** the same stable session id accumulates context and can push a follow-up turn from ~4.6k to ~9k tokens (and much higher if tools were previously involved). For deterministic demos/tests use a fresh account/session or explicit reset; cost measurements must state which session state they used.

## 5. Cortensor ecosystem (measured 2026-12-14 unless noted)

- `api.cortensor.app/v1/models` → **401** `missing_api_key`. No Portal key available in this environment.
- `api.cortensor.app/health`: `tracked_session_count: 11`, every session capacity `1`; pools `gemma4, oss-120b, oss-20b, qwen`; `oss-120b` has `session_count: 0`, "no_pinned_capacity".
- `api.cortensor.app/public/stats/summary` last 24 h (at measurement): **487 requests → 219 completed, 268 failed = 45% success**; p50 **17.7 s**, p95 **436.6 s**; `status.state: "incident"`; disruption-resolved event spans the window.
- Explorer stats: 3,335,905 blocks, 6,677,119 txs, **172 total addresses**, 33,071 txs today (~38.8k tx/address — inference: scripted/sequencer-heavy, not 172 real users).
- Engine/router/contracts closed source: `github.com/cortensor` has 4 public repos (`community-projects`, `installer`, `salt`, deprecated `desktop-app`).
- Chains: Mainnet Lite (Mainnet-0) = Arbitrum One (42161); Mainnet Full (Mainnet-1) = Cortensor COR L3 (4485770); testnets Arb Sepolia / Testnet-1A.
- Products: Portal + API Gateway (OpenAI/Anthropic compatible), Dashboard, Explorer, Router Node (no public URL listed), Corgent (trust oracle; docs only — `corgent.cortensor.network` does not resolve), Bardiel (`bardiel.tech`), PyClaw (local-first agent framework, docs only, no endpoint), OpenMinion (separate project, not a Cortensor product, Apache-2.0, 135 stars/135 forks at research time).
- Docs legal disclaimer (GitBook) calls platform and `$COR` "EXCLUSIVELY EXPERIMENTAL TESTNET/DEVNET SIMULATIONS… ZERO FINANCIAL VALUE"; docs-v2 claims authority to blacklist/freeze/seize wallets.
- $COR as of 2026-12-14: ~$0.000704, mcap **$538K**, −97.2% from ATH $0.02535 (2024-12-25), 24h volume **$6,541** (CoinGecko; circulating supply inconsistent across trackers).
- Community: Discord invite in hackathon brief dead (`Unknown Invite`, code 10006); promised dedicated submission repo nonexistent with unanswered Q&A questions on 2026-11-15, 2026-11-28, 2026-12-13; maintainer confirmed `openminion/openminion` is not the submission target.
- Portal/OpenMinion caveats: 480 s timeout documented; concurrent requests can surface `router_v4_correlation_mismatch` as 502.
- **Implication:** demo must not depend on Portal. Provider-agnostic via config; Portal reliability under agent concurrency is a documented finding, not a dependency.

## 6. Prior art / competitors at Hackathon #5 (research snapshot)

- ~115 submissions; ~40 public repos scanned. Saturated lanes: research brief (×6), issue/PR triage (×9), bounty/airdrop radar (×5), security/guard/sentinel/quorum (×8), probe suites (MinionProbe: 46 issues + 59 merged PRs; Gauntlet 36 probes; amnesia).
- Taken lane: "Cortensor Guard — validated inference routing with retry, escalation and auditable receipts", Router Sentinel, redundant-consensus verifier. We enter it differently via claim-level grounding + genuinely verifiable receipts + approval-gated write + per-phase cost attribution.
- Empty lanes noted: human-in-the-loop UI, long-running scheduling, cross-session memory, cost/metering, verification of claims about shipped work.

## 7. Tooling facts for PQC (verified 2026-12-14)

- `openssl 3.5.5`: has `ML-DSA-44/65/87` and `SLH-DSA`; generated ML-DSA-65 key, signed, verified → "Signature Verified Successfully". Artifacts in `/tmp/opencode/pq` (temporary).
- `cryptography 46.0.5` here has **no** `ml_dsa`/`ml_kem` modules.
- PyPI: `pqcrypto` 1.0.0, `dilithium-py` 1.5.1 (pure Python, `py3-none-any` wheel), `liboqs-python` 0.17.0.
- Plan: sign via OpenSSL CLI (or pure-Python lib) and verify via `dilithium-py` for cross-implementation check.

## 8. Honest non-claims (do not cross)

- No "quantum-safe AI"; PQC protects keys/signatures, not model behavior.
- No PQ transport (TLS X25519MLKEM768 hybrid already exists).
- No ML-KEM encryption of local state as a fix for #618 (fix is permissions/KMS).
- No PQ on-chain claims (EVM is secp256k1/keccak); optional chain anchor is ordering only.
- No claim that Portal was used for the demo unless a real Portal key + successful run exists.
- No claim that all OpenMinion findings are novel; distinguish reproduced upstream issues from our new findings.
- No legal over-claim: compliance files are product hygiene, not legal advice.
- Market/on-chain numbers are point-in-time snapshots and must be labelled with dates.


## 9. Day 2/3 verified facts (2026-12-17, OpenMinion 0.1.26)

- **Tools must return dicts with top-level `observed_at` + `source`.** Original tools returned JSON strings; OpenMinion's freshness verifier did not parse the string payload, causing intermittent "Missing exact-date evidence for an exact-date freshness answer" (`live_day2_summary_run1.json`). Returning dicts puts keys top-level in `tool_results` and fixed it. Evidence extraction in `struk/grounding.py` handles both dict and legacy nested JSON-string shapes.
- **Grounding timestamp normalization:** deterministic claim check extracts dates/times from ISO timestamps; claims like `00:21:36` match `observed_at` fractional timestamps after `_TIMESTAMP`/`_with_timestamp_parts` (test `test_grounding_matches_iso_timestamp_date_and_time_parts`).
- **Live full-flow result (`docs/evidence/day2/live_day2_summary.json`, ok true, 19 checks):**
  - retail order 1042 → ROUTED, answer "Order 1042 was delivered on 2026-12-10 to the front desk.", 13,226 in / 418 out, 6 LLM calls, `lookup_order` evidence `demo_fixture`, grounding passed.
  - normalized cache repeat → CACHE_HIT, 0 tokens/calls/cost, references original receipt.
  - refund propose → APPROVAL_REQUIRED ($84.50, order 1042), 6,606 in / 318 out, 4 calls; approve executes exactly once (`rf_9d65e54e927f4d6cb9e21407d81f1991`), replay same result, one DB row; mode `fixture`; action receipt verifies.
  - taxes → HELD at triage (`out_of_scope`), no tool.
  - Cortensor status → ROUTED, evidence `check_network_status · live`, observed `2026-12-17T00:24:32.703337+00:00`, 12,966 in / 815 out, 6 calls. Live at that moment: gateway status ok, headline "Partial service disruption", state incident; 24h 638 total / 299 completed / 339 failed = 46.87% success; p50 23.516s, p95 436.66s; 11 tracked sessions (gemma4 4, oss-20b 5, qwen 2, oss-120b 0); env prod; maintenance off. Point-in-time only.
  - verify original ok (Ed25519 + ML-DSA-65); tampered receipt (`status`→`ESCALATED`) fails Merkle root + both signatures.
- **UI smoke (`docs/evidence/day2/ui/ui_smoke_summary.json`):** ok true, 29/29 checks, 0 page/console errors; screenshots 01–10. Covers tenant selector, order chips, receipt verify/tamper, approval card approve-once, action receipt verify, ledger/usage, Cortensor switch, signed-out gate, cookie banner, consent modal both-checkbox guard.
- **UI session note:** local UI smoke uses operator-minted session cookie (test-only seed via script, no app bypass); real Google OAuth browser flow still unverified in this environment.
- **Fonts self-hosted:** IBM Plex Mono 400/500/600 + Sans variable under `web/fonts/`, served by `/fonts/{name}`; no Google Fonts request at runtime. Only external browser script remains Google Identity Services.
- **Compliance alignment:** age confirmation is **13+** in UI/Privacy/compliance (was stale 18+ in early docs); privacy deletion wording updated to hard delete of account + linked rows (matches code/test).
- **Costs:** provider returns no currency cost; ledger labels unpriced / `$0.0000` computed from zero price table — never claim provider is free.


## 10. Day 4 verified facts (2026-12-17, follow-up block)

- **Offline test suite:** `41 passed` (`.venv/bin/python -m pytest -q`), including `struk verify` CLI tests (valid exit 0, tampered exit 1, missing manifest exit 2).
- **CLI verify:** `.venv/bin/python -m struk.cli verify docs/evidence/day2/receipt_retail_order.json --manifest keys.json` → `ok: true`, recomputed root matches, exit 0.
- **OpenSSL stock-CLI cross-check:** `scripts/openssl_crosscheck.py` recomputes root (20 leaves, `64d6d889…86ee`) and verifies raw signature bytes with `openssl pkeyutl -verify` outside `struk.verify`: original Ed25519 + ML-DSA-65 both "Signature Verified Successfully"; tampered `status→ESCALATED` root mismatch + both fail. Output: `docs/evidence/day2/openssl_crosscheck.txt`. Still same OpenSSL backend for ML-DSA; not a second implementation.
- **UI smoke rerun after fonts route:** `ok: true`, 29/29 checks, 0 page/console errors, screenshots refreshed in `docs/evidence/day2/ui/`; `/fonts/ibm-plex-mono-400.woff2` HTTP 200.
- **Public docs written:** root `README.md`, `BUILDING_BLOCKS_TESTED.md`, `WHAT_WE_LEARNED.md`, `THREAT_MODEL.md`, `THIRD_PARTY.md`.
- **Upstream:** issue https://github.com/openminion/openminion/issues/1227 and PR https://github.com/openminion/openminion/pull/1228 (base `dev`, commit `cfa708cb6`, 18 freshness-routing tests pass / 32 with contract tests); evidence in `docs/evidence/upstream/`. Both OPEN.
- **Demo video:** `docs/demo/struk_demo.mp4`, 2:59 (179.2s), 1440×900, 25 fps, H.264+AAC, ~7 MB; real Playwright recording of live app with real Gemini/OpenMinion calls; narration synthesized via Google Translate public TTS (disclosed); browser session operator-minted cookie (no app bypass, disclosed); first-visit cookie banner remains visible. Run log `docs/demo/raw/walkthrough.json` (marks 0–156.5s, replies/chips recorded). Intermediate raw `.webm` 33.8 MB and audio are gitignored.
- **Staged audit:** no actual `GEMINI_API_KEY` value in staged files; no `.env`/private keys/`data/`/raw media staged; commits authored/committed only by `Solution <solutionkanu206128@gmail.com>`; no AI co-author trailers; UI/Privacy 13+ consistent; only external browser script is Google Identity Services.

## 11. Clean-clone reproducibility (2026-12-17)

- Cloned `https://github.com/solutiono1/struk.git` branch `phase-2-day2-tools` commit `0c67030` into `/tmp/opencode/struk-clean`; `uv venv --python 3.12 .venv` (Python 3.12.16), `uv pip install -e ".[dev]"` resolved PyPI **openminion 0.1.27**, fastapi 0.168.1, uvicorn 0.58.0.
- `.venv/bin/python -m pytest` → **41 passed, 1 warning in 13.26s** (Starlette/httpx TestClient deprecation warning).
- `python -m struk.cli verify docs/evidence/day2/receipt_retail_order.json --manifest keys.json` → exit 0, `ok: true`, computed root == declared root, Ed25519 + ML-DSA-65 verified.
- `scripts/openssl_crosscheck.py` → exit 0, original verified by stock OpenSSL CLI, tampered rejected.
- TestClient route smoke with temp dirs: health 200, config 200, usage 401 unauthenticated, privacy 200, font 200, keys.json 200.
- Limits: clean clone did not rerun live Gemini/Playwright (no API key/OAuth client in clone); recorded evidence used openminion 0.1.26 editable checkout. Log: `docs/REPRODUCIBILITY.md`.

## 12. PR state (2026-12-17)

- Struk **PR #1** opened: https://github.com/solutiono1/struk/pull/1 (base `main`, head `phase-2-day2-tools`, commits `4093c2e`, `dbf8061`, `0c67030`, `6fd76a7`). OPEN, not merged.
- Upstream OpenMinion issue #1227 and PR #1228: OPEN, awaiting maintainers.

## 13. Independent ML-DSA verification (2026-12-19)

- Installed optional `pqcrypto 1.0.0` (PQClean/liboqs) and added `scripts/mldsa_crosscheck.py`: verifies the OpenSSL-produced ML-DSA-65 signature over the receipt Merkle root with PQClean.
- Result on `docs/evidence/day2/receipt_retail_order.json`: original `VERIFIED`; tampered `status→ESCALATED` raises `InvalidSignatureError`. Output: `docs/evidence/day2/mldsa_pqclean_crosscheck.txt`.
- `tests/test_receipt.py` cross-verifies fresh signed receipts with pqcrypto when the optional `pq` extra is installed (`pytest.importorskip`); default test run still 41 tests.
- Boundary: signing remains OpenSSL-only; this is independent verification, not an independent signing backend.

## 14. Hosted deployment + fixes (2026-12-19)

- Railway service `struk` in project `ciro`, volume `/data` mounted; live at https://struk-production.up.railway.app. Docker image builds Python 3.12 + OpenSSL 3.5.5 from source for ML-DSA-65.
- Health/config live: OpenMinion 0.1.27, pricing configured, signing keys generated at first boot on `/data/keys.json`.
- Hosted live smoke: retail order 1042 `ROUTED` grounded, 13,315 in / 392 out, cost estimate `$0.00391675`, receipt `rcpt_f8d5b86480664a919168cdfb9e3213a2` verified Ed25519 + ML-DSA-65; Cortensor `ROUTED` source `live`; normalized repeat `CACHE_HIT` 0 tokens. Evidence: `docs/evidence/hosted/`.
- Pricing: built-in list-price defaults for `gemini-3.1-flash-lite-preview` ($0.25/$1.50 per 1M tokens), marked estimate; env override. No longer unpriced by default.
- Fixtures: `STRUK_FIXTURES_DIR` overrides bundled data dir for retail and Cortensor snapshot; evidence source becomes `local_fixture`.
- Frontend: all em/en dashes removed from `web/` (0 matches in served HTML).
- Test suite now 44 tests (`tests/test_config_overrides.py`).
- Google OAuth browser sign-in still pending user-created `GOOGLE_CLIENT_ID` with origin `https://struk-production.up.railway.app`.

## 15. Pre-submission fixes (2026-12-19, later)

- Hosted Google OAuth client configured (`GOOGLE_CLIENT_ID` set on Railway); `/api/health` reports `google_auth_configured: true` and the signed-out hosted page renders the real Google Identity Services button. Live browser sign-in click remains the user's final check.
- Root docs moved into `internal/` (`AGENTS.md`, `CLAUDE.md`, `BUILDING_BLOCKS_TESTED.md`, `THIRD_PARTY.md`, `THREAT_MODEL.md`, `WHAT_WE_LEARNED.md`); root keeps `README.md` and `LICENSE`. Internal links updated.
- README rewritten in the style of reference project READMEs (centered header, status table, plain-language story, "what's real and what isn't", screenshots, developer section).
- Real screenshots captured from the hosted site into `docs/screenshots/raw/` and copied to `docs/screenshots/*.png` (`scripts/capture_screenshots.js`): sign-in, retail order, ledger, receipt verified/tampered, approval pending/approved, action receipt, Cortensor live, mobile.
- Hosted bug fixed: refund idempotency is now per account (`UNIQUE(account_id, idempotency_key)`) with automatic migration for existing DBs; the hosted volume migrated in place. Two new regression tests; suite is now **46 passed**.
- Hosted verify of action receipt `rcpt_5cd90207aedb4fb0a5ec2dee7af2b09a`: Ed25519 + ML-DSA-65 both valid.

## 16. Mobile layout rework (2026-12-19)

- Phone layout was jam-packed: wrapped brand tagline + 4-line motto, all topbar buttons on screen, long mono desk note, three stacked prompt rows, and a 2-column receipt drawer. Reworked at `<=640px`: motto/note/scope hidden, desk select + MENU sheet, compact chat bubbles with larger panel height, fade at chat scroll edge, two-line evidence chip (`tool · source` + `seen ...`), swipeable quick prompts, full-width stacked receipt drawer with sticky 2x2 actions and stacked key/value rows; tables scroll horizontally. Added `main > section{min-width:0}` to stop grid min-content overflow.
- Fixed chat auto-scroll after metadata chips render (`scrollChatToEnd`).
- Verified locally (390x844) and live hosted deployment (`scripts/capture_mobile_screenshots.js`, order 2201): no horizontal overflow, no console errors. New raw mobile shot in `docs/screenshots/raw/11_mobile.png`.
- User-supplied backdrop composites (9 desktop shots) copied to `docs/screenshots/backdrop/` and used at the top-level `docs/screenshots/*.png` names referenced by README.

## 17. Merge state (2026-12-19 pre-submission)

- PR #1 merged by author at 03:34 UTC at commit ec3942d. Later work (hosted deploy, pricing/fixtures, PQClean cross-check, per-account refund idempotency + migration, internal docs move, README rewrite, hosted/backdrop screenshots, mobile rework) landed on `phase-2-day2-tools`; PR #2 carries it into `main` (conflict in README resolved to the rewritten README).
