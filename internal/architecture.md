# Architecture

## 1. High-level

```
Browser (web/index.html — reused ledger UI, vanilla JS)
   │  Google Identity Services (sign-in only)
   ▼
FastAPI app/app/main.py  ── Auth: /api/auth/verify, session cookie, account scoping
   │
   ├─ /api/chat ─► struk/runtime.py (OpenMinion Agent, per-turn)
   │                  ├─ struk/routing.py   structured triage (typed output) + fail-safe route
   │                  ├─ struk/tools/*      @tool READ_ONLY / WRITE_SAFE per tenant
   │                  ├─ approval_callback  WRITE_SAFE → hold → user approve → execute
   │                  ├─ struk/grounding.py claims → evidence refs → verdict
   │                  └─ result.stats       run_id, trace, tokens, llm/tool calls
   ├─ struk/ledger.py    per-phase cost attribution → /api/usage
   ├─ struk/cache.py     persistent per-account/tenant cache (SQLite) with original receipt ref
   ├─ struk/receipt.py   canonical JCS + SHA-256 Merkle root + hybrid Ed25519 + ML-DSA-65
   ├─ struk/verify.py    offline verification (CLI + library)
   └─ app/store.py       SQLite: accounts, sessions, messages, ledger, receipts, cache
   │
   └─ tenants/retail.json, tenants/cortensor.json + fixtures
        keys.json (key manifest: key ids, algos, created/rotated dates, public keys)
```

## 2. Repository layout (target)

```
struk/
  app/
    main.py              FastAPI app + routes + static web
    auth.py              Google token verification, signed session cookie, consent
    store.py             SQLite schema + queries (accounts, chats, ledger, cache, receipts)
  struk/
    __init__.py
    runtime.py           OpenMinion Agent wrapper; provider profiles; turn execution
    routing.py           structured triage contract + fail-safe policy
    grounding.py         claim/evidence verification
    ledger.py            cost + usage aggregation
    cache.py             persistent cache
    receipt.py           JCS, merkle, signing (Ed25519 + ML-DSA-65)
    verify.py            offline verifier + CLI
    sign.py              signing backends (OpenSSL CLI / cryptography / dilithium-py)
    tenants.py           tenant config loading + validation
    tools/
      retail.py          lookup_order, get_return_policy, issue_refund
      cortensor.py       check_network_status, lookup_model_catalog
  tenants/
    retail.json
    cortensor.json
    fixtures/retail_orders.json, return_policy.md, cortensor_catalog.json, cortensor_snapshot.json
  web/
    index.html           adapted from solutiono1/receipts public/index.html (credited)
    favicon.svg
  config/
    openminion/agents.json   committed provider config (no secrets; api_key_env only)
  keys.json              key manifest (public parts + metadata; dev private keys gitignored)
  tests/
  docs/                  public: BUILDING_BLOCKS_TESTED.md, WHAT_WE_LEARNED.md, THREAT_MODEL.md
  internal/              this brain (must stay updated)
  .env.example
  pyproject.toml
  README.md
```

## 3. Runtime with OpenMinion 0.1.x

- `Agent(instructions=..., config_path=config/openminion/agents.json, agent_id=..., model=..., tools=[...], session_id=per-user-tenant-conversation, output_type=...)`
- Provider profiles: `cheap` and `strong` are agent profiles in the OpenMinion config (both currently Gemini models via `openai` provider base_url; switchable to Cortensor Portal by editing base_url/model/key env). Per-tenant routing policy selects which profile handles a turn.
- Tools are decorated with `@tool(min_scope="READ_ONLY", idempotent=True)` or `@tool(min_scope="WRITE_SAFE")` so OpenMinion's action policy classifies risk; read-only calls run without prompt, writes require confirmation routed through `approval_callback`.
- **Important operational facts to verify in Day 1:**
  - OpenMinion's config/state resolution: set `OPENMINION_HOME` / `OPENMINION_DATA_ROOT` to project-local dirs, pass explicit `config_path`, keep state DB permissions at 0700/0600 (see #618).
  - `Agent.run()` stats shape: inspect `result.stats`, `result.raw`, `result.metadata`, `result.run_id`, `result.thread_id` on the first real run and record the actual keys here before building the ledger/receipt.
  - Approval callback signature: `(tool_name, args, approval_id) -> bool | Awaitable[bool]` (wrapper in api/agent.py). For async UI approval (hold), Day 2 design: first pass records pending approval + holds turn; user clicks Approve → resume/execute with approval granted (avoid blocking a request thread indefinitely; timeout if needed). Final mechanism to be verified against SDK behaviour in Day 2 and documented here.

## 4. Data contracts

### 4.1 Chat request/response (backwards-compatible with reused UI)
Request: `{ "message": str, "tenant": "retail"|"cortensor" }` (+ session cookie).
Response keeps legacy fields: `reply, model, status (ROUTED|ESCALATED|HELD|CACHE_HIT|CACHE_HIT_ESCALATED), cost, costIsEstimate, routingCost, generationCost, generationCostIsEstimate, criticCost, reason` plus new: `receipt_id, run_id, phases[], evidence[], approval?, verify_url`.

### 4.2 Receipt (signed artifact; exact schema evolves Day 3)
Key sections:
- `version`, `receipt_id`, `created_at`, `tenant`, `account_ref` (pseudonymous id or hash; never raw email unless required — prefer hash), `run_id`, `thread_id`, `session_id`.
- `request`: normalized user message hash + length (maybe text? consider privacy; hash + tenant is enough for verification; store message in own DB).
- `decision`: route, intent, confidence, reasons, hold_reason.
- `phases[]`: name (`triage|answer|verify|tool|grounding`), model/provider, input_tokens, output_tokens, calls, cost_usd, cost_is_estimate, source (`stats` or `estimate`).
- `evidence[]`: tool calls (name, args_hash, result_hash, occurred_at, source_url/fetched_at for external), policy docs, etc.
- `approval`: approval_id, tool_name, invocation_hash, decision (approved/denied), decided_at, actor account ref.
- `grounding`: verdict, claims[{text, evidence_refs[], supported}].
- `answer_hash` / `answer_summary`.
- `integrity`: canonicalization `RFC8785-JCS`, `merkle_root_sha256`, `evidence_count`, `signatures`: [{alg: `Ed25519`, key_id, sig}, {alg: `ML-DSA-65`, key_id, sig}], `manifest_version`.
- Verification: recompute canonical JCS of receipt without `signatures`, recompute merkle root, verify both signatures; any mismatch → FAIL with reason.

### 4.3 Pricing/cost
- Pricing table per provider/model in tenant/config with `exact: bool`; all estimates flagged `costIsEstimate: true`. Never present estimates as billed.
- OpenMinion stats likely give token counts, not currency; cost derived = tokens × table price, marked estimate unless provider pricing response exact (legacy). Record formula in receipt phases (`source`).

### 4.4 SQLite schema (app-local; separate from OpenMinion's own DB)
- `accounts(id, google_sub, email, name, picture, created_at, consent_at, age_confirmed_at)`
- `sessions(token_hash, account_id, created_at, expires_at, revoked_at)` (or signed cookie + server-side lookup)
- `messages(id, account_id, tenant, role, content, status, created_at, receipt_id)`
- `ledger(id, account_id, tenant, run_id, receipt_id, status, model, cost, cost_json, created_at)`
- `receipts(id, account_id, tenant, run_id, json, root_hash, created_at)`
- `cache(account_id, tenant, question_hash, reply, status, model, original_receipt_id, created_at)`
- `approvals(id, account_id, tenant, run_id, tool_name, invocation_hash, args_json, status, created_at, decided_at)`
- `usage` derived from ledger.

## 5. Tenants

| Tenant | System prompt focus | Tools | Demo prompt set |
|---|---|---|---|
| `retail` | Small online retailer support; only answer from tools; refunds need approval | `lookup_order` (RO), `get_return_policy` (RO), `issue_refund` (WRITE_SAFE, approval) | order status; refund request; return policy; repeat question |
| `cortensor` | Cortensor network status assistant; only cite tool results; out-of-scope → hold | `check_network_status` (RO; live health+stats w/ timeout → timestamped bundled snapshot), `lookup_model_catalog` (RO snapshot) | gateway health + p95; which pool has capacity; "fix gateway"/out-of-scope → hold |

Tenant id is part of account namespace for cache and conversations; receipts include tenant.

## 6. Roles of key subsystems

- **Routing (`routing.py`)**: structured triage call (typed output with confidence + reasons) before/within the agent; failure to parse or confidence below threshold fails safe to sensitive/hold. Record exact router call cost; this is what exposes the 11k-token routing cost problem.
- **Approval**: OpenMinion action policy classifies tools; `approval_callback` wired to our approval store/UI. Approval binds exact invocation hash (mirrors OpenMinion's own `stable_invocation_hash`); refund tool idempotent by key so retries cannot double-issue.
- **Grounding (`grounding.py`)**: verifier receives candidate answer + tool result list; returns per-claim evidence refs/verdict using structured output; unsupported claims flagged. Failure fails to "unverified", never silently "grounded".
- **Cost ledger (`ledger.py`)**: reads OpenMinion `result.stats` + our phase instrumentation; attributes per phase; `/api/usage` summary; exposes fixed prompt overhead.
- **Receipts (`receipt.py`, `verify.py`)**: deterministic canonicalization and signing; private keys outside git; public manifest in git (`keys.json`); rotation fields; verify CLI returns machine-readable JSON + exit codes.
- **PQC backends**: Ed25519 via `cryptography`; ML-DSA-65 via OpenSSL CLI (verified working) and/or `dilithium-py` for cross-impl verification. `cryptography` here has no ml_dsa.

## 7. Failure modes and fallbacks

- OpenMinion provider error/timeout → hold status with honest error reason, receipt records failure (no fake answer).
- Cortensor endpoint down/timeout → tool returns bundled snapshot labelled `source: bundled_snapshot, captured_at: ...`; response must not imply live.
- Tool/approval unavailable → HELD, no action.
- Crypto backend missing → verification reports backend unavailable; never silently passes.
- If Day 3 slips: drop optional on-chain anchor, rotation UX, injection corpus (never drop hybrid signing or offline verify).

## 8. Security/privacy notes

- Session cookies: HMAC-signed, httpOnly, sameSite=lax, secure behind TLS; secret from env.
- State/DB permissions locked down (fix #618 pattern locally: dirs 0700, DBs 0600).
- No raw Google tokens stored; only verified claims (sub/email/name/picture) for account.
- Receipts use pseudonymous account reference; deletion removes account-linked rows.
- Rate/size limits on chat input; timeouts on external fetches; no arbitrary shell execution.
