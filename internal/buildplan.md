# Build plan

Legend: [ ] todo · [~] in progress · [x] done · [!] blocked. Update after every work block.

## Phase 0 — Docs brain — [x] done (`b889350`)
- [x] Internal docs, git init, identity `Solution`, branch `main`.
- [!] Remote push/PR blocked until repo/network reachable.

## Day 1 — Working slice — [x] done (`4093c2e` on `phase-1-day1-runtime`)
- [x] Venv, OpenMinion 0.1.26, config; real Gemini smoke; runtime wrapper + receipt v0.
- [x] FastAPI + SQLite + Google auth; reused ledger UI; 16 tests; live evidence.

## Day 2 — Tools, approvals, grounding, cache, both tenants — [x] done locally
- [x] Tenant fixtures + `struk/tools/{retail,cortensor}.py`.
- [x] Structured triage (`TriageVerdict`, confidence, allowlist, hold, degrade); strong model for sensitive.
- [x] Approval hold flow + API + UI card; exact invocation hash, idempotent refund, deny/expire no-execute.
- [x] Claim grounding vs tool evidence; ISO timestamp matching fix; held on failure.
- [x] Persistent SQLite cache with normalized question hash + original receipt reference.
- [x] Consent/age modal, cookie banner, legal pages, delete account, self-hosted fonts.
- [x] Live full-flow smoke 20/20 (`docs/evidence/day2/`), retained run1 failures documented.

## Day 3 — Receipts + PQC seal + verify — [x] done locally
- [x] RFC 8785 JCS + SHA-256 Merkle root + receipt v1 schema.
- [x] Hybrid Ed25519 + ML-DSA-65 signing; public `keys.json`; private keys gitignored; rotation-aware manifest loader.
- [x] Offline verify library/CLI + API + receipt drawer verify/tamper/download.
- [x] Live verification of original and tampered receipt; UI smoke 29/29 + screenshots.
- [ ] OpenSSL independent cross-check recorded in public docs (verify signature bytes outside app verifier).

## Day 4 — Findings, docs, video, submission — [ ] current
- [x] Internal docs refreshed to disk/live evidence.
- [ ] Commit Day 2/3 on phase branch; push/PR if remote reachable.
- [ ] Public docs: README, BUILDING_BLOCKS_TESTED, WHAT_WE_LEARNED (incl. routing-cost table), THREAT_MODEL, THIRD_PARTY.
- [ ] Upstream OpenMinion bug report + substantive fix PR with tests.
- [ ] Clean-clone reproducibility check.
- [ ] Real demo video 1–5 min.
- [ ] Compliance final copy audit; secret/author audit; submission package; user merges.
