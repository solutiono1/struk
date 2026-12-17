# Todo (live checklist)

**Current focus:** Day 2/3 implementation + live evidence complete → commit, then Day 4 deliverables (public docs, upstream fix PR, demo video, submission).

## Phase 0 — docs brain (done, `b889350`)
- [x] Internal docs, git init, Apache-2.0 repo `solutiono1/struk`, author identity `Solution`.
- [!] Remote `solutiono1/struk` not reachable/created yet; push + PR blocked (retry Day 4).

## Day 1 — runtime slice (done, `4093c2e` on `phase-1-day1-runtime`)
- [x] Venv + OpenMinion 0.1.26, config, FastAPI + SQLite + Google auth (mocked tests), reused ledger UI.
- [x] `struk/runtime.py` + receipt v0, 16 offline tests, live Gemini evidence `docs/evidence/day1/`.

## Day 2/3 — tools, approvals, grounding, cache, both tenants, receipts (done locally, commit pending)
- [x] Tenant fixtures: `tenants/fixtures/{retail_orders,return_policy,cortensor_snapshot}.json`.
- [x] Tools: `lookup_order`, `get_return_policy`, `issue_refund` (approval-gated, idempotent), `check_network_status` (live health/stats, timeout, timestamped snapshot fallback), `lookup_model_catalog`.
- [x] Structured triage (`TriageVerdict`, confidence threshold, tenant intent allowlist, fail-safe hold, degrade to loop when unavailable; no keyword lists).
- [x] Approval hold flow: callback stores pending invocation and returns False; only `POST /api/approvals/{id}` executes exact stored args; deny/expire never execute; replay idempotent by invocation hash.
- [x] Grounding: deterministic claim extraction + evidence check; ungrounded answer held; ISO timestamp date/time parts handled.
- [x] Persistent SQLite cache per account+tenant with normalized question hash; survives restart, references original receipt; cache hits cost 0 tokens.
- [x] Receipt v1: RFC 8785 JCS + SHA-256 Merkle root + hybrid Ed25519 + ML-DSA-65; `keys.json` public manifest; `/api/receipts/{id}/verify`, `/api/verify`, `struk verify` CLI; tamper detection.
- [x] Consent/18+ modal, cookie banner, legal pages (`/legal/terms|privacy|cookies`), delete account, `/keys.json`, self-hosted fonts (no external font request).
- [x] 40 offline tests passing.
- [x] Live full-flow smoke `scripts/smoke_day2_live.py`: `ok: true`, 20 checks, single-attempt routes (ROUTED, CACHE_HIT, APPROVAL_REQUIRED, HELD, ROUTED).
- [x] Playwright UI smoke `scripts/ui_smoke_live.js`: 29 checks ok, screenshots under `docs/evidence/day2/ui/`.
- [x] Internal docs updated after work block.
- [ ] Create branch, commit Day 2/3 (+ font route fix), push/PR if remote reachable.

## Day 4 — findings, public docs, video, submission
- [ ] Public docs: `README.md`, `docs/BUILDING_BLOCKS_TESTED.md`, `docs/WHAT_WE_LEARNED.md`, `docs/THREAT_MODEL.md`, `docs/THIRD_PARTY.md`, routing-cost table from measured live runs.
- [ ] Upstream OpenMinion bug report + substantive fix PR (freshness verifier rejects JSON-string tool payloads / optionally profile name indirection), verify locally with tests.
- [ ] Real model-backed demo video (1–5 min) from live run; store in repo/release link.
- [ ] Clean-clone reproducibility check (fresh venv, tests, live smoke with own key).
- [ ] Final compliance copy audit; confirm no secrets/private keys tracked; author check.
- [ ] Final commit/PR; user merges; submit on DoraHacks before 2026-12-18 07:59 UTC.

## Blocked / watch
- GitHub API returned 404 for `solutiono1/struk`; check `gh auth status` and network during Day 4.
- Live Google sign-in browser flow unverified (needs valid OAuth client + authorized JS origin); app-side verification + UI gate tested, local UI smoke uses an operator-minted session cookie.
- Gemini quota can 429 after rapid calls; live smoke paces calls and retries only retryable HELD/RATE_LIMITED up to 4 attempts.

## Done log
- 2026-12-15: research + decisions consolidated; Phase 0 commit `b889350`.
- 2026-12-16: Day 1 runtime, API, UI, tests, live evidence; commit `4093c2e`.
- 2026-12-17: Day 2/3 tools, approvals, grounding, hybrid-signed receipts, both tenants, full live + UI smoke evidence; 40 offline tests.
