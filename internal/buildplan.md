# Build plan

Legend: [ ] todo · [~] in progress · [x] done · [!] blocked. Update after every work block.

## Phase 0 — Docs brain — [x] done (`b889350`)
- [x] Internal docs, git init, identity `Solution`, branch `main`.
- [x] Remote `solutiono1/struk` created and reachable (Day 4 verified via `gh`).

## Day 1 — Working slice — [x] done (`4093c2e` on `phase-1-day1-runtime`)
- [x] Venv, OpenMinion 0.1.26, config; real Gemini smoke; runtime wrapper + receipt v0.
- [x] FastAPI + SQLite + Google auth; reused ledger UI; 16 tests; live evidence.

## Day 2 — Tools, approvals, grounding, cache, both tenants — [x] done (`dbf8061`)
- [x] Tenant fixtures + `struk/tools/{retail,cortensor}.py`.
- [x] Structured triage (`TriageVerdict`, confidence, allowlist, hold, degrade); strong model for sensitive.
- [x] Approval hold flow + API + UI card; exact invocation hash, idempotent refund, deny/expire no-execute.
- [x] Claim grounding vs tool evidence; ISO timestamp matching fix; held on failure.
- [x] Persistent SQLite cache with normalized question hash + original receipt reference.
- [x] Consent/13+ modal, cookie banner, legal pages, delete account, self-hosted fonts.
- [x] Live full-flow smoke 19/19 (`docs/evidence/day2/`), retained run1 failures documented.

## Day 3 — Receipts + PQC seal + verify — [x] done (`dbf8061` + Day 4 follow-up)
- [x] RFC 8785 JCS + SHA-256 Merkle root + receipt v1 schema.
- [x] Hybrid Ed25519 + ML-DSA-65 signing; public `keys.json`; private keys gitignored; rotation-aware manifest loader.
- [x] Offline verify library/CLI + API + receipt drawer verify/tamper/download.
- [x] Live verification of original and tampered receipt; UI smoke 29/29 + screenshots.
- [x] OpenSSL stock-CLI cross-check recorded (`scripts/openssl_crosscheck.py`, `docs/evidence/day2/openssl_crosscheck.txt`).

## Day 4 — Findings, docs, video, submission — [~] final commit/PR pending
- [x] Internal docs refreshed to disk/live evidence.
- [x] Commit Day 2/3 on `phase-2-day2-tools` (`dbf8061`), pushed.
- [x] Public docs: README, BUILDING_BLOCKS_TESTED, WHAT_WE_LEARNED (incl. routing-cost table), THREAT_MODEL, THIRD_PARTY.
- [x] Upstream OpenMinion bug report #1227 + substantive fix PR #1228 with tests (`docs/evidence/upstream/`).
- [x] Real demo video 2:59 recorded live + captions + disclosures (`docs/demo/`).
- [x] Clean-clone reproducibility check + `docs/REPRODUCIBILITY.md` (41 pass on openminion 0.1.27; CLI verify + OpenSSL cross-check exit 0).
- [x] Compliance final copy audit; secret/author audit passed.
- [x] Final docs commit `6fd76a7` + push; **PR #1 open** (https://github.com/solutiono1/struk/pull/1).
- [ ] User merges PR #1 (explicit go) and submits on DoraHacks.

## 2026-12-19 pre-submission — [x] hosted + docs polish
- [x] Railway hosting with volume, Dockerfile (Python 3.12 + OpenSSL 3.5.5), entrypoint key generation.
- [x] Google OAuth client configured on hosted deployment (ID token + JWKS verification).
- [x] Independent ML-DSA-65 verification via PQClean/pqcrypto.
- [x] Per-account refund idempotency + existing-DB migration + 2 regression tests (46 total).
- [x] Root docs moved to `internal/`; README rewritten in reference style with real hosted screenshots.
- [ ] User merges PR #1 and submits on DoraHacks.

## 2026-12-19 mobile pass - [x]
- [x] Rework phone layout (<=640px), MENU sheet, drawer stack, evidence chip split, scroll-edge fade, touch targets.
- [x] Fix grid min-width overflow and post-render chat auto-scroll.
- [x] Deploy and capture hosted mobile shot (`docs/screenshots/raw/11_mobile.png`).
- [x] Copy user backdrop composites into `docs/screenshots/backdrop/` and README image slots.
