# Day 1 evidence — first real run through the API

- Date: 2026-12-15
- OpenMinion: 0.1.26 (local checkout)
- Python: 3.12.16
- Model: `gemini-3.1-flash-lite-preview` via `openai` provider at Google's OpenAI-compatible endpoint
- Surface: `TestClient` against the real FastAPI app and real OpenMinion `Agent` (operator smoke script, no app auth bypass)
- Command (key redacted):

```bash
GEMINI_API_KEY=*** SESSION_SECRET=*** \
STRUK_DATA_DIR=/tmp/struk-smoke-data \
OPENMINION_HOME=/tmp/struk-smoke-om OPENMINION_DATA_ROOT=/tmp/struk-smoke-om \
.venv/bin/python scripts/smoke_live.py "Say hello in one short sentence."
```

Result (full raw output in `live_chat.txt`):

- HTTP 200, status `ROUTED`
- reply: `Hello, how can I help you today?`
- run id: `13155e0f702c42fb8d63f5cb1e6f4b46`
- stats: **4,628 input tokens**, **123 output tokens**, **3 llm calls**, 0 tool calls
- receipt id issued and stored

Notes / honest caveats:

- This run has **no tools**, so it proves the runtime, API, receipt plumbing and UI contract — not the support workflow. Tools/approval land Day 2.
- Dollar cost is `null` here because no price table is configured; the ledger shows "cost unknown" rather than inventing a number.
- During earlier attempts we observed two real SDK behaviours recorded in `internal/findings.md`: the agent profile display name (`Struk`) breaks profile resolution unless it equals the profile key (`struk`), and the built-in freshness guard can replace a correct tool-grounded answer with a refusal when exact-date evidence is not in the expected keys. These are findings, not papered over.
- Re-run evidence if the SDK/model changes; do not edit the raw file, append a new dated run.
