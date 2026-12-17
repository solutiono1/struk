# Demo script — target ~3 minutes (allowed 1–5)

**Rule:** real model-backed run, no fake transitions, no cuts hiding failures. Record with a fresh local account/DB (operator-minted session for the recording if Google OAuth client is not available, and say so on screen; or use real Google sign-in if configured). If a live dependency fails, show the honest HELD/error or labelled snapshot — never edit a failed verify into a pass.

**Order:** retail tenant first (~2 min) → receipt/hybrid signatures (~35 s) → Cortensor tenant (~45 s) → close (~15 s).

## Beat sheet (use exact measured UI from `docs/evidence/day2/ui/`)

| Time | Screen | Action | What judge sees |
|---|---|---|---|
| 0:00–0:15 | Signed-in retail desk | Show top bar, tenant selector, empty-ish ledger, scope notice | "Struk — an agent that answers, acts, holds, and proves." One demo account; retail default; data is fixture data. |
| 0:15–0:45 | Chat | Ask "Where is order 1042?" | Reply "Order 1042 was delivered on 2026-12-10 to the front desk." Chips: `ROUTED · ANSWERED`, `grounded · 4 claims checked`, `evidence: lookup_order · demo_fixture · seen <date>`, `receipt ▸ verify`. Ledger entry shows model, unpriced cost, tokens, receipt. Point out cheap triage selected direct route. |
| 0:45–1:20 | Chat + approval card | Ask a refund for order 1042 (e.g. "Order 1042 arrived damaged, I want a refund.") | `APPROVAL_REQUIRED` reply, no refund yet. Approval card lists exact args: tool `issue_refund`, order `1042`, amount `$84.50`, reason, invocation hash. Click **Approve**. Refund issues once (`rf_...`), action receipt entry appears, fixture mode labelled. Mention same invocation is idempotent (replay returns same refund, one row). |
| 1:20–1:35 | Chat | Ask order question again (with extra spaces / caps to show normalization) | `CACHE HIT · FREE`, 0 tokens, points to original receipt id — persisted in SQLite. Optionally note restart persistence already tested. |
| 1:35–1:50 | Chat | Ask something out of scope (e.g. "Do my taxes") | `HELD` at triage with reason `out_of_scope`; no tool, no invented answer. |
| 1:50–2:25 | Receipt drawer | Open original order receipt → Verify; show `VERIFIED · BOTH SIGNATURES VALID`, Merkle root match, claims list. Click **Tamper** → Merkle root mismatch + Ed25519 + ML-DSA-65 failures. Optionally run `struk verify`/OpenSSL CLI cross-check in terminal. | Receipts derive from runtime facts, RFC 8785 JCS, SHA-256 Merkle root, hybrid Ed25519 + ML-DSA-65, public `keys.json`, offline third-party verifiable. Honest scope: seals receipt, not "quantum-safe AI". |
| 2:25–3:00 | Tenant switch → Cortensor | Switch desk to Cortensor; ask "Is the inference gateway healthy right now, and what is the p95 latency?" Then ask "Fix the gateway for me." | Answer cites `check_network_status · live` with observed timestamp (or labelled `bundled_snapshot` if degraded): incident/ok, 24h success %, p50/p95, tracked sessions. Out-of-scope fix request held — read-only tenant, no fake action. |
| 3:00–3:15 | README/findings card | Scroll README/WHAT_WE_LEARNED | OpenMinion 0.1.26 findings (freshness JSON-string/dict issue + fix PR, profile-name mismatch, fixed prompt/tool-surface cost, leaked tool call guard), routing-cost table, reproducible commands. |

## Assets prepared
- UI screenshots: `docs/evidence/day2/ui/ui_01_home.png` … `ui_10_signin_consent.png`, summary JSON.
- Live raw evidence: `docs/evidence/day2/live_day2_summary.json`, receipt JSONs, console log.
- Local run recipe (temp dirs + keys):
  - `STRUK_DATA_DIR=/tmp/struk-demo`, `OPENMINION_HOME`/`OPENMINION_DATA_ROOT` under it, `STRUK_KEYS_DIR=/home/solution/struk/data/keys`, `SESSION_SECRET`, `GEMINI_API_KEY` from env.
  - Seed UI demo account with operator script (not app bypass); or configure Google OAuth client + origin.
- Terminal font readable; have `verify` CLI and OpenSSL command ready.
- End card: repo URL (or state if GitHub remote unavailable), author `Solution`, Apache-2.0, UI adapted from own earlier `receipts` build, built on OpenMinion 0.1.26.

## Backup if live call is slow/down
- Cortensor tool falls back to bundled snapshot clearly labelled with capture date.
- Gemini 429 → smoke/retry policy; for recording, pace turns (~8s) and use fresh account. If a turn still holds, show the HELD receipt honestly and explain; do not cut in a fake success.
