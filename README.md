# Struk

**An AI support agent that answers, acts, holds, and proves.**

Struk is a working support desk with a receipt for every turn: which model answered, what the runtime measured, which evidence backs the answer, whether a human approved an action, and a receipt a third party can verify offline. Built on the **OpenMinion 0.1 Python SDK** for **Cortensor Hackathon #5**.

> Status: active hackathon build. The ledger UI is reused from our earlier BTL Runtime build; the backend, tools, receipts and verification are rebuilt in Python/OpenMinion. Nothing below is claimed unless the code and a test or recorded run back it.

## What works today (Day 1 slice)

- FastAPI backend with the legacy-compatible routes used by the ledger UI: `POST /api/auth/verify`, `POST /api/chat`, `GET /api/usage`, `GET /api/health`.
- A **real OpenMinion Agent run** against Gemini's OpenAI-compatible endpoint, with run id, session id, token counts, call counts and duration captured from `AgentRunResult`.
- **Runtime-derived receipt v0** per turn: run facts, token/call stats, request/answer hashes, pseudonymous account reference. Stored in SQLite and fetchable at `GET /api/receipts/{id}`.
- Google Sign-In gate: ID token verified server-side against Google's JWKS; one Google account = one isolated account; signed httpOnly session cookie. No bypass flag in the app.
- Honest failure handling: if OpenMinion returns a known failure, an empty answer, or a tool call rendered as prose with no tool execution, the turn is **HELD** and costed, not shown as a successful answer.
- Pytest suite covering auth/session isolation, account isolation, receipt shape and the API contract.

## Not in this slice yet

Tools and approval-gated actions, structured routing, persistent cache, claim-level grounding, both tenants, hybrid post-quantum signatures and the offline verifier are the next phases. They are scoped in `internal/plan.md`; the API shape and receipt schema are built to accept them without a rewrite.

## Run locally

Requires Python 3.12.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e .
cp .env.example .env
# fill GEMINI_API_KEY, GOOGLE_CLIENT_ID, SESSION_SECRET
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Open <http://localhost:8000>. Google Sign-In requires an OAuth 2.0 Web Client in Google Cloud Console with `http://localhost:8000` as an authorized JavaScript origin.

### Environment

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | model key used by OpenMinion's `openai` provider |
| `STRUK_MODEL` | model id (default `gemini-3.1-flash-lite-preview`) |
| `GOOGLE_CLIENT_ID` | Google OAuth client id; also exposed via `GET /api/config` |
| `SESSION_SECRET` | HMAC secret for session cookies (generate a random URL-safe string) |
| `STRUK_DATA_DIR` | SQLite state dir (default `./data`) |
| `OPENMINION_HOME`, `OPENMINION_DATA_ROOT` | project-local OpenMinion state (default `./.openminion`) |
| `STRUK_INPUT_USD_PER_MTOK`, `STRUK_OUTPUT_USD_PER_MTOK` | optional price table; if unset, costs show as unknown rather than invented |

Secrets are never committed. `.openminion/`, `data/` and `.env` are gitignored, and local state dirs are created with `0700` permissions.

## Tests and evidence

```bash
.venv/bin/python -m pytest -q
```

The live smoke run is reproducible (requires a real key and `SESSION_SECRET`):

```bash
GEMINI_API_KEY=... SESSION_SECRET=... \
  .venv/bin/python scripts/smoke_live.py "Say hello in one short sentence."
```

Recorded Day 1 evidence: [`docs/evidence/day1/live_chat.txt`](docs/evidence/day1/live_chat.txt).

## Why this shape

Cortensor sells cheap inference. Businesses will not buy it without a receipt they can check. OpenMinion currently gives us strong local tool/approval primitives but no way for an outside party to prove an approval or an artifact was not altered. Struk builds the missing evidence layer and a reference support app that uses it:

- **Answers** are grounded in tool results, not just model prose.
- **Actions** are approval-gated and bound to an exact invocation hash.
- **Receipts** are derived from runtime facts, hashed and hybrid-signed (Ed25519 + ML-DSA-65), and verifiable offline.
- **Costs** are attributed per phase so "cheap routing" cannot hide its real cost.

PQC here seals the receipt; it is not used to claim anything about model safety, transport or on-chain cryptography. See `internal/truth.md` for the boundary.

## Repository map

- `app/` — FastAPI routes, Google auth, SQLite store
- `struk/` — runtime wrapper, receipt builder, later routing/grounding/verify
- `config/openminion/agents.json` — provider profile (no secrets)
- `web/` — ledger UI adapted from our earlier receipt UI
- `internal/` — truth register, decisions, PRD, architecture, plan, findings, handoff
- `docs/evidence/` — raw recorded evidence

## Credits and license

Ledger UI adapted from our earlier BTL Runtime Hackathon build (`solutiono1/receipts`, July 2026). Backend rebuilt on OpenMinion 0.1.26. OpenMinion is Apache-2.0; this project is Apache-2.0 (see `LICENSE`).
