# Handoff — current state

**Last updated:** 2026-12-16 (start of Day 2)
**Current branch:** `phase-1-day1-runtime` (Day 1 commit about to land)
**Current phase:** Day 1 complete locally → Day 2 next.

## What exists on disk now

- `/home/solution/struk/` — git repo, local identity `Solution <solutionkanu206128@gmail.com>`.
- `internal/` — all brain docs (README, truth, decisions, prd, architecture, design, plan, roadmap, buildplan, todo, handoff, findings, compliance, demo-script, agents/claude.md).
- `app/` — `main.py` (FastAPI routes: `/api/health`, `/api/config`, `/api/auth/verify`, `/api/auth/me`, `/api/auth/logout`, `/api/chat`, `/api/usage`, `/api/receipts/{id}`, `/api/account`, `/`, `/favicon.svg`), `auth.py` (Google RS256 JWKS verification + HMAC session cookie), `store.py` (SQLite: accounts, messages, ledger, receipts, cache, approvals).
- `struk/` — `settings.py`, `runtime.py` (OpenMinion `Agent` wrapper, reply envelope unwrap, failure/leaked-tool-call guards), `receipt.py` (receipt v0).
- `config/openminion/agents.json` — profile `struk` (name must stay lowercase `struk`), model `gemini-3.1-flash-lite-preview`, `api_key_env: GEMINI_API_KEY`.
- `web/index.html` + `favicon.svg` — reused ledger UI adapted to Struk (brand, copy, receipt line, `/api/config` Google client id).
- `tests/` — 16 offline tests (`test_auth.py`, `test_receipt.py`, `test_store.py`, `test_api.py`), all passing.
- `scripts/smoke_live.py` — operator live smoke through real routes + real OpenMinion call (mints local session cookie with `SESSION_SECRET`; no bypass in app code).
- `docs/evidence/day1/` — `live_chat.txt` raw output + `README.md` notes.
- `README.md`, `LICENSE` (Apache-2.0), `pyproject.toml`, `.env.example`, `.gitignore`.
- External: `/home/solution/openminion/` 0.1.26 checkout; `/home/solution/.config/watch/.env` has `GEMINI_API_KEY` (never commit); `/tmp/receipts/` original UI clone.

## Verified Day 1 facts (see `truth.md` §4.1)

- Model `gemini-3.1-flash-lite-preview` works via `openai` provider at Google's OpenAI-compatible endpoint.
- `Agent(agent_id="struk")` requires profile `name == "struk"`; display name `Struk` triggers `UnknownProfileError`.
- With `tools=[]`, reply is `respond(answer="...", freshness="...")` or `{task_update, respond: {answer}}`; unwrapped in `struk/runtime.py`.
- Live smoke turn: 4,628 input / 123 output / 3 llm calls / 0 tool calls, ~? s, receipt `rcpt_385ccf...`, status ROUTED.
- Freshness guard rejects tool dates unless an `observed_at`-style key exists → Day 2 tools must include `observed_at`.
- Default tool surface (no explicit list) blew up to 89,821 input tokens / 12 calls / 10 tool calls and a budget refusal → always pass explicit `tools=[...]`.
- `goog` verification uses local JWKS + `cryptography` (google-auth not installed).

## Exact next step (Day 2)

1. Commit Day 1 on `phase-1-day1-runtime` (done in same session).
2. Create branch `phase-2-day2-tools`.
3. Implement tenant fixtures + tools per `buildplan.md` Day 2:
   - `struk/tenants.py` or `struk/tools.py`: `lookup_order`, `get_return_policy`, `issue_refund` (WRITE_SAFE, approval-gated, idempotent), `check_network_status` (live with timeout + timestamped bundled snapshot fallback), `lookup_model_catalog`.
   - Every tool result must include `observed_at` ISO UTC and `source` so grounding + freshness checks pass.
4. Runtime: explicit tool lists per tenant; capture tool events from `AgentRunResult`; structured triage (`output_type` or JSON contract) with confidence + fail-safe hold; no keyword lists.
5. Approval flow: when model requests `issue_refund`, create pending approval row, return HELD/APPROVAL_REQUIRED with approval id + exact args, never execute; `POST /api/approvals/{id}` approve/reject from UI; on approve execute idempotently by invocation hash.
6. Grounding: verify each numeric/factual claim in reply against tool outputs; attach evidence refs to receipt; if ungrounded → hold or flag honestly.
7. Persistent cache table keyed by `(account_id, tenant, normalized question hash)` (plus tenant-scoped) — return cached reply with receipt referencing original receipt id; survives restarts.
8. UI: tenant selector (retail default), approval card, evidence chips, cache badge. Compliance: consent/age modal on sign-in, cookie banner, legal pages, delete account button.
9. Tests + live runs (retail): order lookup, return policy, refund propose → approve, repeat question cache hit, out-of-scope hold; Cortensor tenant: network status live/snapshot, catalog. Capture evidence in `docs/evidence/day2/`.
10. Update docs, commit, push/PR if remote exists.

## Decisions locked (do not relitigate)

- Name **Struk**; repo `solutiono1/struk`; Apache-2.0; retail tenant first, Cortensor second; both built.
- Google sign-in only, one Google account = one user account, no bypass in app code; tests mock verifier.
- OpenMinion Python runtime; FastAPI backend reusing old UI routes; Gemini via OpenAI-compatible provider; Portal not a dependency.
- PQC = hybrid Ed25519 + ML-DSA-65 over SHA-256 Merkle root of JCS receipt; offline verify; honest claims only.
- Only author/contributor `Solution <solutionkanu206128@gmail.com>` (GitHub `solutiono1`), **no AI co-authors**; phase branch → push → PR; **never merge without explicit user go**.

## Known gotchas

- GitHub calls from box intermittently time out; retry.
- PostgreSQL not used; SQLite. DB file 0600, dirs 0700.
- Never write API keys into repo; `SESSION_SECRET` required for live server/smoke (ephemeral random if unset).
- `tools=[]` vs explicit tools: always pass explicit list to avoid 89k-token tool surface blow-up.
- Session history accumulates: live smoke may grow tokens; for clean measurements use fresh temp `STRUK_DATA_DIR`/`OPENMINION_HOME`.
- UTF-8 JSON file: `web/index.html` — keep edits minimal and consistent.
- Deadline: **2026-12-18 07:59 UTC** — today is 2026-12-16. Prioritise working end-to-end demo over extra polish.

## How to resume if the agent dies

Read `internal/README.md` → `agents/claude.md` → `truth.md` → `decisions.md` → `handoff.md` → `todo.md` → `buildplan.md`. Run `git status`, `git log --oneline -5`, `.venv/bin/python -m pytest -q`, then continue from the first unchecked item in `todo.md`/`buildplan.md` matching disk.
