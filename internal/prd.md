# PRD — Struk

## 1. One-liner

**Struk is an AI support agent that answers, acts, holds, and proves.** Every reply comes with a receipt: which model served it, what it cost per phase, which tool results back each claim, whether a human approved the action, and a hybrid post-quantum signature anyone can verify offline.

## 2. Problem

1. Support bots are black boxes: no per-conversation cost, one model for everything, no visible routing.
2. Bots assert answers and take actions without evidence or accountability. A "cheap" route on OpenMinion isn't cheap: the fixed brain prompt is ~11k tokens, so classifier + answer + verifier calls can cost more than one strong call.
3. Receipts that live only in a UI are not receipts. Nothing is signed, hashed or replayable; a third party cannot verify what happened or that a human approved a refund.
4. Businesses (and judges/programs) need evidence they can verify without trusting the machine that produced it — years later, including against "harvest now, forge later" signature forgery.

## 3. Target users

- **Primary (demo):** an online retailer's support desk. Routine order/policy questions get a fast cheap route; refunds are sensitive actions behind an approval gate; repeats come from persistent cache; every answer is itemized and provable.
- **Secondary (same engine, second tenant):** Cortensor-native network assistant. Answers questions about Cortensor gateway health/capacity from read-only tools with timestamped, hashed evidence; anything out of scope (e.g. "fix the gateway", "refund my stake") is held for a human.
- **Payer/buyer of the receipt layer:** anyone running agents on metered inference (starting with the Cortensor/OpenMinion ecosystem) who needs cost attribution and third-party-verifiable outcome records.

## 4. Goals (hackathon success criteria)

| Goal | Scoring weight | How we win it |
|---|---|---|
| Working functionality | 25% | Real model-backed run, tools, approval hold, persistent cache, verification UI, two tenants |
| SDK usage | 20% | OpenMinion `Agent`, `@tool` scopes, `approval_callback`, structured output, provider config, sessions/memory, real run stats |
| Reproducibility/demo | 20% | README + `.env.example`, offline echo tests, real Gemini path, 3-min video, one-command verify |
| Building-block findings | 25% | Reproduced OpenMinion issues (#719, #1074, #618, #603) + new measured cost-of-routing table + identity/signing gap issue + small substantive fix PR |
| Cortensor relevance | 10% | Cortensor tenant, Portal reliability measurement, receipt layer directly addresses trust/economics thesis; no fake Portal claims |

## 5. Non-goals (out of scope)

- No on-chain anchor required (stretch only; never called PQC).
- No PQ transport, no PQ chain, no "quantum-safe AI" marketing.
- No BTL Runtime integration.
- No real payments/refunds/emails; all actions use fixtures/stubs and are labelled.
- No user registration/password system; Google sign-in only.
- No mobile app, no multi-tenant admin console.

## 6. Functional requirements

### 6.1 Auth and accounts
- Google Sign-In gate (Google Identity Services) → `POST /api/auth/verify` verifies token → signed httpOnly session cookie → one account per Google email.
- First login records consent (Terms/privacy, 13+, cookie notice) — no pre-ticked boxes.
- Account deletion endpoint/UI removes user's chats, ledger, cache and receipts.
- All user data scoped by account id (SQLite).

### 6.2 Chat + routing
- `POST /api/chat` with message + tenant id (default `retail`) returns reply + ledger fields matching legacy UI shape plus receipt metadata.
- Structured triage returns `{intent, route, confidence, reasons, hold_reason}` via typed output; low confidence → hold (fail-safe). No keyword lists.
- Cheap/strong provider profiles configured per tenant; routing choice recorded in receipt with per-phase token/cost stats.

### 6.3 Tools + approvals
- Retail: `lookup_order` (READ_ONLY), `get_return_policy` (READ_ONLY), `issue_refund` (WRITE_SAFE, approval-gated, idempotent by order+amount+reason; fixture ledger).
- Cortensor: `check_network_status` (READ_ONLY live health + public stats, timeout + timestamped bundled snapshot fallback), `lookup_model_catalog` (READ_ONLY bundled snapshot).
- Approval flow: tool requiring confirmation triggers OpenMinion `approval_callback` / hold; UI shows Approve/Deny; approval hash recorded in receipt. Approval idempotent, no double refund.

### 6.4 Grounding + verification
- Claims in final answer mapped to evidence refs (tool call result ids/hashes) via structured verifier step.
- Verifier verdict (grounded / partially grounded / unsupported) shown as evidence chips; unsupported claims labelled, not hidden.

### 6.5 Persistent cache
- Exact normalized question cache per tenant/account stored in SQLite/OpenMinion memory, survives restart.
- Cache hit returns stored reply + original receipt reference, cost 0, status `CACHE_HIT` / `CACHE_HIT_ESCALATED`; never caches held/escalated? (Escalated answers may be cached as `CACHE_HIT_ESCALATED` as in legacy UI, only if policy allows; never cache HELD.)

### 6.6 Receipts (the core artifact)
- Receipt built from actual runtime facts, not UI assertions: `receipt_id`, `tenant`, `account_id`/pseudonymous user ref, `run_id`, `trace_id`/thread, timestamps, model calls per phase, token + cost attribution, tool calls with args hash/results hash, approval record (invocation hash, decision, approval id), grounding verdict, final answer hash, cache lineage.
- Canonical JSON (RFC 8785 JCS) → SHA-256 Merkle root over evidence items → hybrid signature: Ed25519 + ML-DSA-65 (both must pass) → key id from `keys.json` manifest.
- Offline verifier (`struk verify <receipt.json>` / `python -m struk verify`): recomputes canonical hashes/root, verifies both signatures; tamper in any field fails; does not need producer secret. Cross-check with OpenSSL CLI.
- Receipts viewable from ledger entry in the UI; downloadable JSON.

### 6.7 Cost ledger
- Per-phase attribution from OpenMinion `result.stats`: total input/output tokens, llm calls by purpose; convert with configured pricing table, exact vs `est.` labelled.
- `/api/usage` returns per-account/tenant summary for UI.
- Publish measured cost table showing fixed-prompt cost reality (#1074).

### 6.8 Compliance/professionalism
- See `compliance.md`: no unsupported claims, dependency/SDK audit, consent, cookie banner, TOS, data deletion, age confirmation, cookie policy, no fake reviews; email unsubscribe documented N/A.

## 7. Non-functional requirements

- Python 3.12, FastAPI, Pydantic v2 typed contracts; OpenMinion 0.1.x real runtime.
- Tests deterministic offline (echo provider or fake provider) + optional live smoke test marked separately.
- Secrets never committed. `.env.example` only.
- Accessible, legible UI reusing the existing paper-receipt ledger visual language; no framework rewrite.
- Reproducible: `uv sync`/venv setup + run command documented; `pytest` passes offline.

## 8. Success metrics (for the submission)

- Demo shows, uninterrupted: real model answer → tool-grounded claims → approval-gated refund → cache hit after restart → signed receipt → tamper fails → OpenSSL verifies → both tenants.
- `internal/findings.md` has at least 2 reproduced issues + 1 new measured finding + 1 upstream issue/PR link.
- README + `internal/BUILDING_BLOCKS_TESTED.md` + `internal/WHAT_WE_LEARNED.md` complete and truthful.
- No claim in README/UI/video that is not backed by a file, test, or measurement.
