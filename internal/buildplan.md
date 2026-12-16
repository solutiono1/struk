# Build plan (current phase = Day 1)

Legend: [ ] todo · [~] in progress · [x] done · [!] blocked. Update after every work block.

## Phase 0 — Docs brain — [x] done locally
- [x] Create project dir + internal docs (all files)
- [x] Git init, repo-local identity `Solution <solutionkanu206128@gmail.com>`, branch `main`
- [x] Commit Phase 0 docs (`b889350`)
- [!] Remote `solutiono1/struk` not created yet by user (push/PR blocked until then)

## Day 1 — Working slice behind real UI — [x] done locally (commit pending push)

### D1.1 Environment + scaffold
- [x] Create `.venv` (Python 3.12) and install OpenMinion (local `/home/solution/openminion` or `openminion==0.1.26`), fastapi, uvicorn, httpx, google-auth, pytest, python-dotenv
- [x] `pyproject.toml`, `.gitignore`, `.env.example`, `config/openminion/agents.json` (no secrets)
- [x] Verify import + OpenMinion version; record in handoff

### D1.2 OpenMinion runtime + real Gemini run
- [x] Confirm working model id + base URL with a tiny real run; record latency/tokens
- [x] Inspect `AgentRunResult.raw/stats/metadata` shape on real run and a tool call; record exact keys in architecture/handoff
- [x] Project-local OpenMinion state dirs, permissions 0700/0600
- [x] `struk/runtime.py`: run one turn, capture facts (run_id, session, stats, model, tool events)
- [x] Script `scripts/smoke_live.py` for reproducible live smoke evidence

### D1.3 FastAPI + storage + auth
- [x] `app/store.py`: SQLite tables accounts, sessions, messages, ledger, receipts (+ cache stub)
- [x] `app/auth.py`: Google ID token verification (`google-auth`), HMAC session cookie, `/api/auth/verify`, `/api/auth/me`, logout, account isolation
- [x] `app/main.py`: routes `/api/health`, `/api/chat`, `/api/usage`, `/api/auth/verify`; static `web/`; `/api/chat` calls runtime, stores ledger + receipt v0
- [x] Tests mock Google verifier; account isolation test

### D1.4 Reuse UI
- [x] Copy `/tmp/receipts/public/index.html` + favicon → `web/` (keep original untouched in /tmp)
- [x] Adapt copy/branding: Struk wordmark, remove BTL mentions, OpenMinion wording, footer credit; credentials note
- [x] Wire response fields incl. `receipt_id`; render `receipt #` line per ledger entry; update usage panel mapping to our `/api/usage`
- [x] Verify sign-in gate route works with mocked/test session (and real Google config instructions)

### D1.5 Tests + evidence + docs + commit
- [x] pytest offline suite (echo/fake provider, auth mocked, contract tests)
- [x] One live Gemini chat through FastAPI; capture evidence (command/output, summary in handoff)
- [x] Update `truth.md`/`architecture.md` if stats/API findings differ; update todo/handoff/buildplan
- [~] Commit on branch `phase-1-day1-runtime`; push + PR if remote exists

## Day 2 — Tools, approvals, grounding, cache, both tenants — [ ] not started
(hightlights; expand when starting)
- Tenants loader + retail/cortensor configs + fixtures
- Tools (READ_ONLY × 2, WRITE_SAFE approval-gated refund w/ idempotency; Cortensor status + catalog read-only)
- Structured triage with confidence, fail-safe hold; no keyword lists
- Approval hold flow + UI card
- Grounding verifier + evidence chips
- Persistent SQLite cache across restarts + cache badge/original receipt ref
- Consent/age modal, cookie banner, legal pages, delete account
- Tests + live runs + routing-cost measurements

## Day 3 — Receipts + PQC seal + verify — [ ] not started
- JCS canonicalization + SHA-256 Merkle root + Pydantic schema
- Hybrid Ed25519 + ML-DSA-65 signing (OpenSSL CLI / dilithium-py), `keys.json` manifest
- Offline `verify` CLI, tamper tests, cross-impl OpenSSL check
- Receipt drawer UI (verify/tamper/manifest/cost breakdown); UI freeze
- Policy pages finalized; compliance audit
- Tests + docs + commit/PR

## Day 4 — Findings, docs, video, submission — [ ] not started
- Findings consolidated with dated evidence; routing-cost table
- Upstream issue + substantive fix PR (identity/signing gap)
- README, BUILDING_BLOCKS_TESTED, WHAT_WE_LEARNED, THREAT_MODEL, THIRD_PARTY
- Demo video (real model run, 3 min)
- Final compliance copy audit + clean-clone reproducibility check
- Final commit/PR; user merges; submit
