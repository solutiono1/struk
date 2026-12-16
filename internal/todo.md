# Todo (live checklist)

**Current focus:** Day 1 slice complete locally → Day 2 (tools, approvals, grounding, cache, both tenants).

## Day 1 (done locally, commit pending)
- [x] Create `/home/solution/struk` + `internal/` docs
- [x] Git init with user identity; docs draft
- [x] Commit docs (Phase 0)
- [x] Project venv + dependencies
- [x] OpenMinion config profiles + real Gemini smoke run; inspect stats shape
- [x] `struk/runtime.py` turn wrapper + receipt v0 capture
- [x] FastAPI app + SQLite store + Google auth (mocked in tests)
- [x] Reused `web/index.html` wired to new backend
- [x] Offline tests pass (16)
- [x] Live Gemini evidence recorded (`docs/evidence/day1/`)
- [x] Docs updated (truth/architecture/handoff/buildplan/todo)
- [~] Branch `phase-1-day1-runtime`, commit, push + PR when remote exists

## Day 2 (current)
- [ ] Tenant configs + fixtures (retail + Cortensor snapshot)
- [ ] OpenMinion tools: `lookup_order`, `get_return_policy`, `issue_refund` (approval-gated, idempotent), `check_network_status`, `lookup_model_catalog`
- [ ] Structured triage/decide (no keyword lists), fail-safe hold
- [ ] Approval hold flow + API + UI card
- [ ] Claim grounding verifier + evidence attach
- [ ] Persistent SQLite cache across restarts
- [ ] Consent/age modal, cookie banner, legal pages, delete account UI
- [ ] Tests + live runs + routing-cost measurement

## Blocked
- [ ] Push / PR / merge: waiting for user to create `solutiono1/struk` (and user merge approval)

## Upcoming (not started yet)
See `buildplan.md` Day 3–4.

## Done
- 2026-12-15: All research + decisions consolidated in `internal/`.
- 2026-12-15/16: Day 1 slice — FastAPI + OpenMinion runtime + receipt v0 + Google auth + adapted UI + 16 tests + live evidence.
