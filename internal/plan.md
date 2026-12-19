# Plan — 4-day sequence and phases

Deadline: **2026-12-19 07:59 UTC**. Today: 2026-12-15. Each day/phase ends with: tests/evidence, docs updated, commit on a phase branch, push + PR, wait for user merge.

## Phase 0 — Docs brain (2026-12-15 morning)
- Create `/home/solution/struk`, `internal/` docs (truth, decisions, PRD, architecture, design, plan, roadmap, buildplan, todo, handoff, findings, compliance, demo script, agent rules).
- Init local git as `Solution <solutionkanu206128@gmail.com>`, branch `main`. Commit docs.
- Remote `solutiono1/struk` does not exist yet (user will create). Push/PR once it exists.

## Day 1 — Working slice behind the real UI
1. Project scaffold: `pyproject.toml`, venv (Python 3.12), deps (openminion from local checkout or PyPI pin, fastapi, uvicorn, pydantic, httpx, google-auth, pytest, cryptography, dilithium-py later).
2. OpenMinion config profiles (`cheap`, `strong`) using Gemini OpenAI-compatible endpoint; project-local state dirs with safe permissions (0700/0600).
3. `struk/runtime.py`: single-turn `Agent` wrapper with real run; inspect and record `result.stats`/`raw` shape; real Gemini run proves tool calling works.
4. FastAPI routes: `/api/health`, `/api/chat`, `/api/usage`, `/api/auth/verify` (+ static `web/`); session cookie + account store minimal (SQLite) so one Google account = one account.
5. Copy `solutiono1/receipts/public/index.html` → `web/index.html`, adapt branding/copy/fetch fields; wire real response fields (model/status/cost/routing/generation/critic/receipt_id). Keep Google gate working.
6. Receipt v0: capture actual runtime facts (run_id, session/thread, stats, model, tool calls if any) into a JSON receipt record (unsigned yet), stored + returned.
7. Tests: offline provider/echo path for routes, auth verifier mocked, contract tests; one live Gemini smoke run script/manual evidence.
8. Update docs; commit; PR once remote exists.

**Day 1 done when:** browser login gate present, `/api/chat` returns real Gemini answer through OpenMinion, ledger entry shows real stats-derived numbers + receipt id, `/api/usage` sums them, tests pass offline, evidence recorded in internal docs.

## Day 2 — Tools, approvals, grounding, cache, both tenants
1. Tenants loader + `tenants/retail.json`, `tenants/cortensor.json`, fixtures.
2. Retail tools: `lookup_order`, `get_return_policy`, `issue_refund` (WRITE_SAFE, approval-gated, idempotency key, fixture refund ledger).
3. Cortensor tools: `check_network_status` (live health+stats, timeout → bundled snapshot, timestamp/hash), `lookup_model_catalog`.
4. Structured routing contract `{intent, route, confidence, reasons}`; threshold → hold; remove keyword lists.
5. Approval flow: store pending approval, UI Approve/Deny card, execute on approve, record invocation hash + decision; idempotent refund.
6. Grounding verifier: claims → evidence refs → verdict; evidence chips.
7. Persistent SQLite cache per account+tenant surviving restart; cache hit shows original receipt ref and $0.
8. UI: tenant switcher, approval card, evidence chips, cache badge, consent/age modal, cookie banner, legal page stubs, delete account.
9. Tests for all above with mocked provider; live runs for both tenants; findings measurements (routing cost table).
10. Update docs; commit; PR.

## Day 3 — Real receipts, PQC seal, offline verify
1. `receipt.py`: JCS canonicalization (RFC 8785), SHA-256 Merkle root over evidence items, receipt schema (Pydantic), persisted + downloadable.
2. Signing: Ed25519 (`cryptography`) + ML-DSA-65 (OpenSSL CLI and/or `dilithium-py`); `keys.json` manifest with key ids/algs/created/rotation; private keys in ignored dir with 0600.
3. `verify.py` offline CLI: recompute root, verify both signatures, tamper detection, machine-readable exit; cross-impl check (sign one impl, verify other / OpenSSL).
4. Wire signing into chat flow; receipt drawer UI with verify + tamper demo + key manifest.
5. Legal/policy pages (Terms, Privacy, Cookie policy, Data deletion) linked.
6. Tests: round-trip, every-field tamper, wrong key, manifest rotation, OpenSSL cross-check; offline.
7. **UI freeze end of Day 3.** Update docs; commit; PR.

## Day 4 — Proof, findings, video, submission
1. Findings: consolidate reproduced issues (#719, #1074, #618, #603) with commands + outputs and dates; publish measured routing-cost table; file upstream issue for identity/signing gap; open substantive fix PR upstream (signed-artifact helper); link both in docs.
2. Public docs: README (pitch, quickstart, architecture, demo, credits, license), `internal/BUILDING_BLOCKS_TESTED.md`, `internal/WHAT_WE_LEARNED.md`, `internal/THREAT_MODEL.md`, third-party/license audit.
3. Demo video (3 min, real model-backed): retail flow, approval, cache, receipt verify/tamper, Cortensor tenant; no cuts faking functionality.
4. Final compliance copy audit (no unsupported claims) + `.env.example` reproducibility check from clean clone (echo tests offline + live instructions).
5. Submission checklist: repo public, README current, video link, DoraHacks fields, PR merged on user go.

## Cut list if Day 3 slips
- Drop optional on-chain anchor (not started; never headline).
- Drop key-rotation UX (keep manifest fields + rotation test if possible).
- Drop injection corpus test.
- **Never drop:** hybrid signing, offline verify, approval-gated action, persistent cache, real-model demo, findings.
