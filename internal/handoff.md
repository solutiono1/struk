# Handoff — current state

**Last updated:** 2026-12-17 (after Day 2/3 implementation + live + UI smoke)
**Branch:** `phase-1-day1-runtime` (dirty Day 2/3 work; create `phase-2-day2-tools` or similar before commit)
**Deadline:** 2026-12-18 07:59 UTC.

## What exists on disk

- `struk/` — repo, local author `Solution <solutionkanu206128@gmail.com>`; Apache-2.0.
- `app/main.py` — FastAPI routes: health/config, auth verify/me/logout, chat (cache, triage, runtime, approvals), approvals list/decide, usage, receipts + verify, account delete, `/keys.json`, `/legal/{page}`, `/fonts/{name}`, `/`, favicon. Security headers middleware.
- `app/auth.py` — Google ID-token verification (local JWKS + `cryptography`), HMAC session cookie, consent enforcement.
- `app/store.py` — SQLite accounts, sessions, messages, ledger, receipts, cache entries, approvals, refunds; permissions 0700 dirs / 0600 DB.
- `struk/settings.py`, `routing.py` (Pydantic triage, confidence, allowlist, fail-safe), `grounding.py` (dict + legacy JSON-string evidence extraction, ISO date/time claim matching), `approvals.py`, `jcs.py` (RFC 8785), `signing.py` (Ed25519 + ML-DSA-65 via OpenSSL), `verify.py`, `receipt.py` (receipt v1), `runtime.py` (OpenMinion Agent wrapper, approval callback capture, grounding hold, phase token aggregation).
- `struk/tools/{retail,cortensor}.py` — dict-returning tools with top-level `observed_at` + `source`; refund execution only via approved endpoint; Cortensor status live fetch with timeout + dated bundled snapshot fallback.
- `tenants/fixtures/` — retail orders (1042 etc.), return policy, Cortensor snapshot.
- `web/index.html` — ledger UI: tenant selector (retail default), dynamic prompts, approval cards, chips (status/cache/grounding/evidence), consent/18+ modal, cookie banner, receipt drawer verify/tamper/download, ledger/usage, delete account, legal links. Self-hosted IBM Plex fonts under `web/fonts/`.
- `web/legal/{terms,privacy,cookies}.html`.
- `keys.json` — public signing manifest (Ed25519 raw + ML-DSA-65 PEM); private keys in gitignored `data/keys/` (must set `STRUK_KEYS_DIR=/home/solution/struk/data/keys` for temp-dir live runs).
- `config/openminion/agents.json` — profile `struk` (must stay lowercase), Gemini `gemini-3.1-flash-lite-preview` via `openai` provider base URL.
- `tests/` — **40 passing** offline tests (`test_auth.py`, `test_receipt.py`, `test_store.py`, `test_api.py`, `test_day2.py`).
- `scripts/smoke_day2_live.py` — full live end-to-end smoke through FastAPI + real OpenMinion/Gemini; retries only retryable HELD 429/RATE_LIMITED up to 4 attempts, records attempts.
- `scripts/ui_smoke_live.js` — Playwright browser smoke (Chromium default; Firefox fallback; `STRUK_UI_LD_LIBRARY_PATH` needed for Chromium libs here). 29 checks, screenshots + `ui_smoke_summary.json` in `docs/evidence/day2/ui/`.
- `docs/evidence/day1/`, `docs/evidence/day2/` — raw live summaries, receipt JSON, console outputs, UI screenshots, retained failed `live_day2_summary_run1.json`.
- `internal/` — brain docs (updated 2026-12-17).

## Verified live evidence (2026-12-17)

`docs/evidence/day2/live_day2_summary.json` → `ok: true`, 20 checks, `docs/evidence/day2/live_day2_console.txt`.
- Order `"Where is order 1042?"` → ROUTED, reply "Order 1042 was delivered on 2026-12-10 to the front desk." 13,226 in / 418 out, 6 LLM calls, tool `lookup_order` (demo_fixture), grounding passed. Receipt verifies both signatures.
- Cache repeat `"  where is   ORDER 1042? "` → CACHE_HIT, 0 tokens/calls/cost, references original receipt.
- Refund propose → APPROVAL_REQUIRED, $84.50 order 1042, 6,606 in / 318 out, 4 calls; approve issued `rf_9d65e54e927f4d6cb9e21407d81f1991`; replay same result, one refund DB row; action receipt verifies; mode still `fixture`.
- Out-of-scope taxes → HELD at triage (`intent: out_of_scope`, `route: hold`), no tool.
- Cortensor status → ROUTED, evidence `check_network_status · live`, observed `2026-12-17T00:24:32.703337+00:00`, 12,966 in / 815 out, 6 calls. Live: gateway ok, state incidental/`incident`, 24h 638 requests / 299 completed / 339 failed = 46.87% success, p50 23.516s, p95 436.66s, 11 tracked sessions (gemma4 4, oss-20b 5, qwen 2, oss-120b 0), env prod, maintenance off.
- Verify original ok; tampered (`status` → `ESCALATED`) fails Merkle root + both signatures.

Earlier failed run preserved (`live_day2_summary_run1.json`): freshness verifier rejected JSON-string tool payloads (fixed in our tools by returning dicts with top-level `observed_at`); then grounding false-positive on ISO timestamp parts (fixed + test).

UI smoke (`docs/evidence/day2/ui/ui_smoke_summary.json`): `ok: true`, 29/29 checks, no page/console errors; screenshots `ui_01_home.png` … `ui_10_signin_consent.png`.

## Gotchas / rules

- OpenMinion `Agent` profile `name` must equal config key `struk`.
- Always pass explicit `tools=[...]`; default surface blew up to 89k tokens.
- Tools must return dicts with top-level `observed_at` (freshness guard).
- OpenAI-compatible Gemini call can 429 after rapid turns; triage itself also spends quota.
- Costs show as `— (unpriced)` / `$0.0000` because no price table configured; honest, not "free".
- `npm`/Playwright is in `/home/solution/ciro/node_modules`; Chromium missing libnspr4/nss3, workaround `LD_LIBRARY_PATH=/home/solution/.cache/ms-playwright/firefox-1572/firefox`; Firefox works without it.
- Local UI smoke auth: operator seeds temp DB with `upsert_account`, mints cookie via `create_session_token` from `SESSION_SECRET`; **no bypass in app code**. Never commit `.env`, `data/`, or private keys.
- Do not merge PR without explicit user go; only author/committer `Solution <solutionkanu206128@gmail.com>`, no AI trailers.

## Exact next steps (Day 4)

1. Commit Day 2/3 work (branch, public `keys.json`, fonts, evidence, no secrets); check remote/`gh auth`, push/open PR if possible.
2. Public docs + routing-cost table from measured runs; update compliance checklist to done/audited.
3. Upstream OpenMinion freshness JSON-string bug fix in `/home/solution/openminion` + tests, push branch/fork, open issue/PR as `solutiono1` if credentials/network allow.
4. Record real demo video (1–5 min) from live app; store under `docs/` or link; no fake transitions.
5. Clean-clone reproducibility, final compliance/secret/author audit, submit on DoraHacks.
