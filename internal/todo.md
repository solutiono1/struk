# Todo (live checklist)

**Current focus:** Branch pushed; **PR #1 open** at https://github.com/solutiono1/struk/pull/1. Remaining: user review/merge (explicit go), DoraHacks submission by **2026-12-19 07:59 UTC** (confirmed live 2026-12-19 03:25 UTC; ~4.5h left).

## Phase 0 — docs brain (done, `b889350`)
- [x] Internal docs, git init, Apache-2.0 repo `solutiono1/struk` (public, reachable via `gh`), author identity `Solution`.

## Day 1 — runtime slice (done, `4093c2e` on `phase-1-day1-runtime`)
- [x] Venv + OpenMinion 0.1.26, config, FastAPI + SQLite + Google auth (mocked tests), reused ledger UI.
- [x] `struk/runtime.py` + receipt v0, 16 offline tests, live Gemini evidence `docs/evidence/day1/`.

## Day 2/3/4 — tools, approvals, grounding, cache, both tenants, receipts, docs, video (done on `phase-2-day2-tools`)
- [x] Tenant fixtures + tools (`lookup_order`, `get_return_policy`, `issue_refund` approval-gated/idempotent, `check_network_status` live + snapshot fallback, `lookup_model_catalog`).
- [x] Structured triage (`TriageVerdict`, confidence threshold, tenant intent allowlist, fail-safe hold, degrade to loop).
- [x] Approval hold flow: callback stores pending invocation and returns False; only `POST /api/approvals/{id}` executes exact stored args; deny/expire never execute; replay idempotent by invocation hash.
- [x] Grounding: deterministic claim extraction + evidence check; ISO timestamp handling; ungrounded answer held.
- [x] Persistent SQLite cache per account+tenant with normalized question hash; survives restart; 0 tokens/calls on hit.
- [x] Receipt v1: RFC 8785 JCS + SHA-256 Merkle root + hybrid Ed25519 + ML-DSA-65; public `keys.json`; API verify + `struk verify` CLI; tamper detection; OpenSSL stock-CLI cross-check (`docs/evidence/day2/openssl_crosscheck.txt`, `scripts/openssl_crosscheck.py`).
- [x] Consent/13+ modal, cookie banner, legal pages, delete account, `/keys.json`, self-hosted IBM Plex fonts (`/fonts/{name}` allowlist + OFL license).
- [x] **41 offline tests passing** (added `struk verify` CLI test).
- [x] Live full-flow smoke `scripts/smoke_day2_live.py`: `ok: true`, **19/19 checks** (single-attempt routes); raw evidence + retained failed run1 in `docs/evidence/day2/`.
- [x] Playwright UI smoke `scripts/ui_smoke_live.js` rerun after fonts): `ok: true`, **29/29 checks**, 0 page/console errors, screenshots `ui_01`–`ui_10` in `docs/evidence/day2/ui/`.
- [x] Public docs: `README.md`, `BUILDING_BLOCKS_TESTED.md`, `WHAT_WE_LEARNED.md` (routing-cost table), `THREAT_MODEL.md`, `THIRD_PARTY.md`.
- [x] Upstream OpenMinion bug report + tested fix PR: issue **#1227**, PR **#1228** (`fix(freshness): accept dated evidence inside JSON-string tool results`, 18 tests pass); evidence in `docs/evidence/upstream/`.
- [x] Real model-backed demo video: `docs/demo/struk_demo.mp4` (2:59, live browser run, TTS narration disclosed, captions, `docs/demo/README.md`).
- [x] Clean-clone reproducibility check → `docs/REPRODUCIBILITY.md` (GitHub clone of `phase-2-day2-tools` at `0c67030`; uv venv Python 3.12.16; PyPI resolved `openminion 0.1.27`; **41 passed** in 13.26s; CLI verify exit 0; OpenSSL cross-check exit 0; route smoke 200/401 as expected).
- [x] Compliance final copy audit; secret/private-key/author audit passed on staged tree 2026-12-17 (repeated on final commit before PR).
- [x] Commit `docs/REPRODUCIBILITY.md` + doc note, push `phase-2-day2-tools`, open **PR #1** to `main` (https://github.com/solutiono1/struk/pull/1, OPEN, not merged).
- [ ] User reviews/merges PR #1 (explicit go) and submits on DoraHacks before deadline.

## Blocked / watch
- Live Google sign-in browser flow unverified (needs valid `GOOGLE_CLIENT_ID` + authorized JS origin); app-side verification + UI gate + consent modal tested; local UI/demo use operator-minted session cookie, no app bypass.
- Gemini quota can 429 after rapid calls; live smoke paces calls and retries only retryable HELD/RATE_LIMITED up to 4 attempts.
- OpenMinion PR #1228 is open awaiting maintainer review; do not merge/claim accepted.

## Done log
- 2026-12-15: research + decisions consolidated; Phase 0 commit `b889350`.
- 2026-12-16: Day 1 runtime, API, UI, tests, live evidence; commit `4093c2e`.
- 2026-12-17: Day 2/3 tools, approvals, grounding, hybrid-signed receipts, both tenants, live 19/19 + UI 29/29 evidence, commit `dbf8061` (40 tests then).
- 2026-12-17: CLI + 41 tests, public docs, upstream issue #1227/PR #1228, OpenSSL cross-check, demo video, UI smoke rerun 29/29 after fonts; commit `0c67030` pushed.
- 2026-12-17: clean-clone check passed (`docs/REPRODUCIBILITY.md`; 41 pass on openminion 0.1.27); final docs commit `6fd76a7` pushed; **PR #1 opened** to `main`.
- 2026-12-19 (mobile): reworked phone layout, MENU, stacked receipt drawer, evidence chip, chat fade; deployed + hosted capture `docs/screenshots/raw/11_mobile.png`; backdrop composites from user copied into `docs/screenshots/backdrop/` and README.
- 2026-12-19 (later): set hosted `GOOGLE_CLIENT_ID`; fixed per-account refund idempotency + migration (46 tests); moved root docs to `internal/`; rewrote README; captured real hosted screenshots into `docs/screenshots/`.
- 2026-12-19: corrected deadline to 2026-12-19 07:59 UTC (`ec3942d`); added independent ML-DSA-65 verification with PQClean/`pqcrypto` (`scripts/mldsa_crosscheck.py`, `docs/evidence/day2/mldsa_pqclean_crosscheck.txt`, optional `pq` extra).
