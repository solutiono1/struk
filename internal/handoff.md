# Handoff — current state

**Last updated:** 2026-12-15 (Day 1, start)
**Current branch:** `main` (repo freshly initialized locally at `/home/solution/struk`; no remote yet)
**Current phase:** Phase 0 docs nearly done → starting Day 1.

## What exists on disk now

- `/home/solution/struk/` — git repo initialized (`main`), local identity `Solution <solutionkanu206128@gmail.com>`.
- `internal/` — docs: README, truth, decisions, prd, architecture, design, plan, roadmap, buildplan, todo, handoff, findings, compliance, demo-script, agents/claude.md. No app code yet at time of this snapshot (will be updated as Day 1 proceeds).
- External resources:
  - `/home/solution/openminion/` — OpenMinion 0.1.26 checkout; venv `/home/solution/openminion/.venv` (Python 3.12.16); config `.openminion/agents.json` (Gemini via openai provider; model currently `gemini-3.1-flash-lite-preview`; verify working model id during Day 1).
  - `/tmp/receipts/` — clone of user's prior `solutiono1/receipts` (UI to reuse at `public/index.html` + favicon).
  - `/home/solution/.config/watch/.env` — contains working `GEMINI_API_KEY` (do not commit).
  - `/tmp/opencode/pq/` — PQC smoke artifacts (temporary).

## Exact next step

1. Finish Phase 0 commit (`git add internal && git commit`).
2. Create project venv + install deps; copy provider config; run a real OpenMinion turn and inspect `AgentRunResult.stats/raw` to finalize Day 1 runtime contract.
3. Build `app/` + `struk/` + `web/` Day 1 slice per `buildplan.md`.
4. Update this file + todo/buildplan/truth after every block.

## Decisions already locked (do not relitigate)

- Name **Struk**; repo `solutiono1/struk`; license Apache-2.0; retail tenant first, Cortensor second; both built.
- Google sign-in only, one account per Google account, no demo bypass in app code; tests mock verifier.
- OpenMinion Python runtime; FastAPI backend reusing old UI routes; Gemini via OpenAI-compatible provider; Portal not a dependency.
- PQC = hybrid Ed25519 + ML-DSA-65 over SHA-256 Merkle root of JCS receipt; offline verify; honest claims only.
- Only author/contributor `Solution <solutionkanu206128@gmail.com>` (GitHub `solutiono1`), **no AI co-authors**; phase branch → push → PR; **never merge without user's explicit go**.

## Known gotchas

- GitHub API/HTTPS from this box intermittently times out (`000` / TLS timeout); PyPI worked at last check. Retry network ops; don't mistake `000` for availability.
- OpenMinion first turn can fail with #719 (`task_update`) — capture and report if seen; don't paper over it. `hello` costs ~11k input tokens (#1074) and creates world-readable state DBs unless dirs lock down (#618). Use project-local `OPENMINION_HOME`/`OPENMINION_DATA_ROOT` and pass explicit `config_path`.
- State/DB dirs: chmod 0700, DB files 0600.
- Working Gemini key is in `/home/solution/.config/watch/.env`, load into env (never write into repo). `OPENAI_API_KEY` there has no credits.
- Model name in current config may be stale; test before locking.

## How to resume if the agent dies

Read `internal/README.md` → `agents/claude.md` → `truth.md` → `decisions.md` → `handoff.md` → `todo.md` → `buildplan.md`. Then run `git status`, `git log --oneline -5`, and continue from the first unchecked item in `todo.md`/`buildplan.md` that matches disk.
