# Building Blocks Tested

OpenMinion version: **0.1.26** (Python 3.12.16; editable checkout at `/home/solution/openminion` during development, installed as `openminion>=0.1.26,<0.2` by `pyproject.toml`). Model in recorded runs: `gemini-3.1-flash-lite-preview` through OpenMinion's `openai` provider pointed at Google's OpenAI-compatible endpoint.

Every claim below maps to code in this repo and/or raw evidence in `docs/evidence/`. Items marked **reproduced upstream issue** were observed locally; we distinguish them from findings we fixed/reported.

## 1. Blocks Struk actually runs

| # | OpenMinion building block | How Struk uses it | Evidence / code | Status |
|---|---|---|---|---|
| 1 | `Agent(instructions=..., config_path=..., agent_id=..., model=..., tools=[...], session_id=...)` | One agent per chat turn; agent id stays lowercase `struk` matching `agents.struk.name`; session id per account+tenant (`struk-<account>-<tenant>`) | `struk/runtime.py`, `config/openminion/agents.json` | Tested offline + live |
| 2 | `Agent.run(message, session_id=..., timeout_seconds=..., approval_callback=...)` and `AgentRunResult` (`text`, `output`, `raw`, `run_id`, `thread_id`, `run_state`, `stats`, `metadata`) | Captures run id, session, per-turn stats, model, call counts, tool events; converted into receipt phases/usage | `struk/runtime.py`, `struk/receipt.py`; receipts: `docs/evidence/day2/receipt_*.json` | Tested offline + live |
| 3 | Tool authoring via `from openminion import tool`, `@tool(min_scope="READ_ONLY", idempotent=True)` / `@tool(min_scope="WRITE_SAFE", idempotent=True)` | Defines five tools across two tenants; OpenMinion exposes schema to model and routes execution | `struk/tools/retail.py`, `struk/tools/cortensor.py`; evidence `lookup_order` and `check_network_status` live | Tested offline + live |
| 4 | Explicit `tools=[...]` selection | Each tenant passes only its own tool list; avoids the default tool surface blow-up (see F10) | `struk/runtime.py`; Day 1 evidence `docs/evidence/day1/live_chat.txt` (tools=[] case) | Tested live |
| 5 | Action policy / approval callback path for `WRITE_SAFE` | `issue_refund` never runs in the model loop. The callback stores the exact pending invocation and returns `False`; OpenMinion stops. A human approve endpoint executes the stored args idempotently | `struk/approvals.py`, `struk/runtime.py`, `app/main.py` `/api/approvals/{id}`, `tests/test_day2.py`; live refund | Tested offline + live + replay |
| 6 | Structured output / JSON envelope | Triage uses a direct `httpx` JSON call with Pydantic `TriageVerdict` (not `Agent(output_type=...)`) so routing has separate token accounting; OpenMinion agent replies are unwrapped from `respond`/`task_update` envelopes | `struk/routing.py`, `struk/runtime.py`; tests `test_triage_validates_pydantic_schema_and_tenant_allowlist`, `test_triage_unavailable_degrades_instead_of_blocking` | Tested offline + live |
| 7 | Freshness verification | The runtime's freshness guard requires dated evidence for date-sensitive answers. Tool results include top-level `observed_at`; dict returns keep the key visible in `tool_results` | `struk/tools/*.py`, `struk/grounding.py`; pre-fix failure `live_day2_summary_run1.json`, post-fix `live_day2_summary.json` | Hit live, fixed on our side + upstream PR |
| 8 | Failure/envelope surfacing | Runtime guards hold empty replies, provider failures, and replies that look like leaked raw tool calls; receipt records honest status/reason | `struk/runtime.py`; tests `tests/test_api.py` runtime failure hold | Tested offline |
| 9 | Provider/profile config | `openai` provider → Gemini OpenAI-compatible endpoint; optional `cortensor` provider profile remains as a config switch (no Portal key used) | `config/openminion/agents.json` | Gemini profile tested live; Cortensor provider not exercised (401 without key) |
| 10 | Local state/storage | `OPENMINION_HOME`/`OPENMINION_DATA_ROOT` pointed at project-local dirs; Struk locks its own dirs `0700`/DB `0600` | `struk/settings.py`, `app/store.py`; tests for settings/DB | Tested offline; OpenMinion's own DB permission issue (#618) not patched upstream by us |

Not used from OpenMinion: channels/daemon, browser/portal routing, memory store, scheduler, identity/signing (absent), hosted Portal.

## 2. Findings and reproduction status

| ID | Finding | Type | Evidence | Status / action |
|---|---|---|---|---|
| F8 | **Freshness verifier ignores dated evidence inside JSON-string tool payloads.** `_contains_dated_evidence` only recurses dict/list/tuple, so `data: '{"observed_at": ...}'` fails exact-date freshness with `Missing exact-date evidence for an exact-date freshness answer.` | New bug in 0.1.26, ours | Pre-fix live run `docs/evidence/day2/live_day2_summary_run1.json`; source `modules/brain/runtime/verification/policy.py`; [`docs/evidence/upstream/`](../docs/evidence/upstream/) | **Upstream issue [#1227](https://github.com/openminion/openminion/issues/1227), PR [#1228](https://github.com/openminion/openminion/pull/1228)** against `dev` (18 tests pass in `test_freshness_routing.py`). Workaround in Struk: tools return dicts with top-level `observed_at` |
| F7 | **Profile `name` vs `agent_id` mismatch.** `agents.struk.name="Struk"` + `Agent(agent_id="struk")` raises `UnknownProfileError: Unknown agent profile 'Struk'`; ingress resolves profile `.name` as the id | Reproduced bug in 0.1.26, ours | Research session command/output recorded in `internal/truth.md`; committed config keeps lowercase `struk` | Documented; workaround in config; not included in #1228 |
| F5 | **"Cheap routing" overhead.** Fixed large prompt per OpenMinion call means multi-call checks can dominate cost; measured token/call table in `WHAT_WE_LEARNED.md` | Measurement, ours | `docs/evidence/day1/live_chat.txt`, `docs/evidence/day2/live_day2_summary.json` | Published with caveats (unpriced currency costs, fresh sessions, single provider) |
| F9 | **Leaked tool-call prose as answer.** A session with prior tool context and tools disabled returned `file.list(path=".")` as final text with 0 tool calls | Reproduced behavior; guard ours | Day 1 research/live smoke notes, `struk/runtime.py` guard | Runtime holds such replies; not reported upstream separately |
| F10 | **Default tool surface token blow-up.** No explicit tool list + tool-triggering prompt produced 89,821 input tokens / 12 calls / 10 tool calls and a budget refusal; `tools=[]` hello used 4,628 tokens / 3 calls | Usage/configuration finding | Internal research notes (`internal/truth.md`), Day 1 `live_chat.txt` for restricted case | Always pass explicit `tools=[...]` |
| F11 | Grounding timestamp normalization (ours, not upstream): ISO timestamp time parts initially false-positived as unsupported claims | Our bug | `tests/test_day2.py::test_grounding_matches_iso_timestamp_date_and_time_parts` | Fixed + tested |
| F6 | **No signing primitives in OpenMinion `identity/`.** Approvals bind via plain `stable_invocation_hash`; artifacts are not third-party verifiable | Architectural gap, ours | Source audit of 0.1.26 `modules/identity/`; our receipt design in `struk/signing.py` | Addressed in Struk with hybrid-signed receipts; documented, not a drive-by upstream PR |
| F1–F4 | Upstream issues **#719**, **#1074**, **#618**, **#603** (first-turn task-condition failure, large fixed prompt/retries, world-readable state DB, daemon fallback session ownership) | Reproduced during research / upstream-known | Research notes in `internal/truth.md` and `internal/findings.md`; #1074-scale token overhead also reflected in our measurements | Cited as context only; not claimed as new findings or fixed by this PR |

## 3. What is proven vs not proven

**Proven by tests/evidence here**
- Real OpenMinion Agent turns with Gemini return tool-backed answers and phase stats; explicit tenant tool lists run the expected tools.
- Approval callback intercepts `issue_refund`; only human approval executes; idempotent replay returns the same refund with one DB row.
- OpenMinion freshness rejected JSON-string dated payloads in a real run before our dict workaround (raw failed run kept alongside the passing run).
- The receipt verifier detects content tampering via Merkle root + both signatures.

**Not proven / out of scope**
- Independent **signing** for ML-DSA-65 (signing remains OpenSSL-only). Independent **verification** is tested with PQClean via `pqcrypto` (`scripts/mldsa_crosscheck.py`, optional `pq` extra); the default verifier still uses OpenSSL.
- Real Google OAuth browser flow end-to-end (server-side token verification is tested with generated keys; UI smoke uses an operator-minted session).
- Hosted Cortensor Portal inference (no key; Portal degraded — see `WHAT_WE_LEARNED.md`). Cortensor tenant reads only public health/stats endpoints.
- Upstream acceptance/merge of #1227/#1228; both are open and awaiting maintainer review.
