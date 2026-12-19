# Handoff — current state

**Last updated:** 2026-12-17 (after clean-clone reproducibility check)
**Branch:** `phase-2-day2-tools` (committed `dbf8061`, `0c67030`, `6fd76a7`; pushed). **PR #1 OPEN** to `main`: https://github.com/solutiono1/struk/pull/1 — do NOT merge without explicit user go.
**Deadline:** 2026-12-19 07:59 UTC.

## What exists on disk

- `struk/` — repo, local author `Solution <solutionkanu206128@gmail.com>`; Apache-2.0.
- `app/main.py` — FastAPI routes: health/config, auth verify/me/logout, chat (cache, triage, runtime, approvals), approvals list/decide, usage, receipts + verify, account delete, `/keys.json`, `/legal/{page}`, `/fonts/{name}`, `/`, favicon. Security headers middleware.
- `app/auth.py` — Google ID-token verification (JWKS + `cryptography`), HMAC session cookie, consent enforcement.
- `app/store.py` — SQLite accounts, sessions, messages, ledger, receipts, cache entries, approvals, refunds; permissions 0700 dirs / 0600 DB.
- `struk/settings.py`, `routing.py`, `grounding.py`, `approvals.py`, `jcs.py`, `signing.py` (Ed25519 + ML-DSA-65 via OpenSSL), `verify.py`, `receipt.py`, `runtime.py`, `cli.py` (`struk verify`).
- `struk/tools/{retail,cortensor}.py` — dict-returning tools with top-level `observed_at` + `source`.
- `tenants/fixtures/` — retail orders/return policy, Cortensor timestamped fallback snapshot.
- `web/index.html` — ledger UI: tenant selector (retail default), quick prompts, approval cards, chips, consent/13+ modal, cookie banner, receipt drawer verify/tamper/download, ledger/usage, delete account, legal links. Self-hosted IBM Plex fonts under `web/fonts/` (+ `OFL.txt`).
- `web/legal/{terms,privacy,cookies}.html`.
- `keys.json` — public signing manifest; private keys in gitignored `data/keys/` (`STRUK_KEYS_DIR=/home/solution/struk/data/keys` for temp-dir live runs).
- `config/openminion/agents.json` — profile `struk` (lowercase), Gemini `gemini-3.1-flash-lite-preview` via `openai` provider.
- `tests/` — **41 passing** offline tests (`.venv/bin/python -m pytest -q`).
- Public docs at repo root: `README.md`, `BUILDING_BLOCKS_TESTED.md`, `WHAT_WE_LEARNED.md`, `THREAT_MODEL.md`, `THIRD_PARTY.md`.
- `docs/evidence/day1/`, `docs/evidence/day2/` — live summaries, receipts, console, screenshots, retained failed `live_day2_summary_run1.json`, `openssl_crosscheck.txt`.
- `docs/evidence/upstream/` — `fix_pr_1228.patch`, `issue_1227.json`, `pr_1228.json`, `openminion_freshness_tests.txt`.
- `docs/demo/` — `struk_demo.mp4` (2:59, 7 MB), `poster.png`, `subtitles.srt`, `raw/walkthrough.json`, `raw/record_console.txt`, `README.md` (disclosures: TTS narration, operator-minted cookie, fixture data). Raw `.webm` + audio intermediates gitignored.
- `scripts/` — `smoke_day2_live.py`, `ui_smoke_live.js`, `record_demo.js`, `make_demo_video.py`, `openssl_crosscheck.py`.
- `internal/` — brain docs updated 2026-12-17.

## Verified live evidence (2026-12-17)

`docs/evidence/day2/live_day2_summary.json` → `ok: true`, **19 checks**.
- Order 1042 → ROUTED, "Order 1042 was delivered on 2026-12-10 to the front desk.", 13,226 in / 418 out, 6 calls, `lookup_order` (demo_fixture), grounding passed.
- Cache repeat → CACHE_HIT, 0 tokens/calls/cost, references original receipt.
- Refund propose → APPROVAL_REQUIRED, $84.50, 6,606 in / 318 out, 4 calls; approve issued `rf_9d65e54e927f4d6cb9e21407d81f1991`; replay same result, one DB row; action receipt verifies.
- Out-of-scope taxes → HELD at triage (`out_of_scope`), no tool.
- Cortensor status → ROUTED, live source, observed `2026-12-17T00:24:32.703337+00:00`, 12,966 in / 815 out, 6 calls; point-in-time: state incident, 46.87% success (299/638), p50 23.516s, p95 436.66s, 11 sessions.
- Verify original ok (both signatures); tampered fails root + both signatures.
- `scripts/openssl_crosscheck.py` → original verified by stock `openssl pkeyutl -verify` for both algorithms; tampered rejected (`docs/evidence/day2/openssl_crosscheck.txt`).

UI smoke (`docs/evidence/day2/ui/ui_smoke_summary.json`), rerun after fonts route: `ok: true`, 29/29, no page/console errors; screenshots `ui_01_home.png` … `ui_10_signin_consent.png`; `/fonts/ibm-plex-mono-400.woff2` HTTP 200.

Demo video: recorded live 2026-12-17 against fresh temp DB with real Gemini/OpenMinion calls (order, receipt verify/tamper, refund approve, cache, tax hold, Cortensor live status, read-only hold); narration TTS synthesized; browser session operator-minted (no OAuth client configured); all disclosed in `docs/demo/README.md`.

## Upstream OpenMinion contribution

- Issue **https://github.com/openminion/openminion/issues/1227** (OPEN)
- PR **https://github.com/openminion/openminion/pull/1228** (OPEN, base `dev`, head `solutiono1:fix/freshness-json-string-evidence`, commit `cfa708cb6`)
- Local checkout `/home/solution/openminion` on branch `fix/freshness-json-string-evidence`, fork remote `fork`.
- `tests/brain/test_freshness_routing.py`: 18 passed; with `test_tgcr_verifier_contract.py`: 32 passed.

## Gotchas / rules

- OpenMinion `Agent` profile `name` must equal config key `struk`.
- Always pass explicit `tools=[...]`; default surface blew up to 89k tokens.
- Tools must return dicts with top-level `observed_at` (freshness guard).
- Gemini can 429 after rapid turns; live smoke paces/retries retryable responses up to 4 attempts.
- Costs show `— (unpriced)` / `$0.0000` because no price table configured; never claim provider is free.
- Playwright at `/home/solution/ciro/node_modules`; Chromium needs `LD_LIBRARY_PATH=/home/solution/.cache/ms-playwright/firefox-1572/firefox`, Firefox works directly.
- Render final video with subtitles force_style `FontSize=8,MarginV=36,BorderStyle=3,Outline=1` (PlayRes scaling ≈3.1×).
- Local UI/demo auth: operator seeds temp DB + mints cookie via `create_session_token` (no app bypass). Never commit `.env`, `data/`, private keys.
- Never merge PR without explicit user go; only author/committer `Solution <solutionkanu206128@gmail.com>`, no AI trailers.

## Clean-clone check (2026-12-17)

Fresh clone of `https://github.com/solutiono1/struk.git` at `phase-2-day2-tools` `0c67030` → `/tmp/opencode/struk-clean`; `uv venv --python 3.12`, `uv pip install -e ".[dev]"` resolved PyPI `openminion 0.1.27` (recorded evidence used 0.1.26), fastapi 0.168.1, uvicorn 0.58.0.
- `pytest`: **41 passed, 1 warning in 13.26s**
- `struk verify` on committed receipt: exit 0, root match, Ed25519 + ML-DSA-65 verified
- `scripts/openssl_crosscheck.py`: exit 0, original verified, tampered rejected
- TestClient route smoke: `/api/health` 200, `/api/config` 200, `/api/usage` 401 unauth, `/legal/privacy` 200, font 200, `/keys.json` 200
Log + limits: `docs/REPRODUCIBILITY.md`.

## 2026-12-19 pre-deadline additions

- Deadline corrected: DoraHacks live page `2026-12-19 07:59 UTC` (commit `ec3942d`).
- Independent ML-DSA-65 **verification** via `pqcrypto` (PQClean/liboqs): `scripts/mldsa_crosscheck.py` → original verified, tampered rejected (`docs/evidence/day2/mldsa_pqclean_crosscheck.txt`); optional `pq` extra.
- Google OAuth live test pending user-created `GOOGLE_CLIENT_ID`; local server running on :8000. Guide given.

## 2026-12-19 hosted state

- Live: https://struk-production.up.railway.app (Railway project `ciro`, service `struk`, volume `/data`).
- Hosted live run verified: order 1042 routed + grounded, receipt verified (Ed25519 + ML-DSA-65), Cortensor live routed, cache hit. Evidence in `docs/evidence/hosted/`.
- Pricing default estimates enabled; `STRUK_FIXTURES_DIR` pluggable; em/en dashes removed from frontend; 44 tests.
- Pending: user creates Google OAuth Web Client with authorized JS origin `https://struk-production.up.railway.app`; then set `GOOGLE_CLIENT_ID` on Railway (`railway variable set GOOGLE_CLIENT_ID=... --service struk`) and test browser sign-in.

## 2026-12-19 late state

- Google OAuth client id configured on Railway; hosted `/api/health` shows `google_auth_configured: true`; GIS button renders on the hosted sign-in page. Pending: user's real browser sign-in click.
- Refund idempotency bug found on hosted shared DB and fixed (`UNIQUE(account_id, idempotency_key)` + migration); deployed and verified live; 46 tests pass.
- Root research docs moved to `internal/`; README rewritten in reference style; screenshots captured from hosted site in `docs/screenshots/` (user may supply backdrop versions).
- PR #1 still open (not merged). Upstream PR #1228 still open.

## 2026-12-19 mobile pass

- Phone UI reworked and deployed (compact topbar + MENU, fade edge, two-line evidence chip, swipeable prompts, stacked receipt drawer). Verified hosted 390x844 with fresh question, no overflow, no console errors. Raw new mobile shot `docs/screenshots/raw/11_mobile.png`; awaiting optional backdrop composite from user if they want it styled like the desktop set.
- Desktop screenshots replaced with the user's backdrop composites in `docs/screenshots/backdrop/` (same filenames at `docs/screenshots/`).
- PR #1 was merged by the author at 2026-12-19 03:34 UTC (ec3942d). All later commits are on PR #2, merged to main on explicit author go (2026-12-19). README conflict with author's main edit resolved in favour of the rewritten README. Upstream PR #1228 still open.

## PR status

- **PR #1:** https://github.com/solutiono1/struk/pull/1 — base `main`, head `phase-2-day2-tools`, includes commits `4093c2e` (Day 1), `dbf8061` (Day 2/3), `0c67030` (Day 4), `6fd76a7` (reproducibility). OPEN; not merged.
- Upstream OpenMinion issue #1227 / PR #1228: both OPEN.

## Exact next steps (user-side)

1. Review PR #1; **user** merges when ready (agent must not merge).
2. User submits on DoraHacks before 2026-12-19 07:59 UTC using README, demo video `docs/demo/struk_demo.mp4`, and PR/repo links.
3. If a real Google OAuth client becomes available, test live browser sign-in (only untested external step).
