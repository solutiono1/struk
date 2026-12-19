# Struk — internal docs index

**Product:** Struk — an AI support agent that answers, acts, holds, and proves.
**Hackathon:** Cortensor Hackathon #5 (DoraHacks 2418). Deadline **2026-12-19 07:59 UTC**.
**Repo:** `solutiono1/struk` (user creates the GitHub repo; local working dir `/home/solution/struk`).
**Runtime:** OpenMinion 0.1.x Python SDK. **Status:** Day 4 follow-up (docs/video/upstream done; clean-clone + PR pending).

## Read order before doing anything

1. [agents/claude.md](agents/claude.md) — strict operating rules (identity, git, PRs, evidence, scope).
2. [truth.md](truth.md) — every verified fact, measurement, and boundary. Single source of truth.
3. [decisions.md](decisions.md) — locked decisions and why (ADR log).
4. [prd.md](prd.md) — what we are building and for whom.
5. [architecture.md](architecture.md) — system design and data contracts.
6. [design.md](design.md) — UI/UX and demo surface.
7. [plan.md](plan.md) + [roadmap.md](roadmap.md) — 4-day sequence and longer view.
8. [buildplan.md](buildplan.md) + [todo.md](todo.md) — what is being built right now, what is done.
9. [handoff.md](handoff.md) — current state, exact next step, how to resume after an agent dies.
10. [findings.md](findings.md) — OpenMinion findings (issue/PR candidates) with evidence state.
11. [compliance.md](compliance.md) — 10 professionalism/compliance items and their status.
12. [demo-script.md](demo-script.md) — 3-minute video plan.

## Update rule (must)

After **every** work session or phase, update: `todo.md`, `handoff.md`, `buildplan.md` (status), and `decisions.md` if any decision changed. If a fact changes (issue closed, API changed, measurement repeated), update `truth.md` with date + source. Never let `handoff.md` describe a state that does not exist on disk.

## Ground rules

- If it is not backed by a file path, a command output, a test, or a linked source, it is labelled **unverified** or not claimed.
- This repo is public-legible; nothing in `/internal` should contain secrets. API keys live in env / `/home/solution/.config/watch/.env` only.
- Legal/compliance text in this repo is product hygiene, not legal advice.
