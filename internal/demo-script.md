# Demo script — 3 minutes (target, 1–5 allowed)

**Rule:** real model-backed run, no fake transitions, no cuts hiding failures. Record with a clean account signed in via Google; if a live dependency fails, show it honestly (hold/error receipt) — do not pre-script the model.

**Order:** retail tenant first (~2 min) → receipt/PQC (~30–40 s) → Cortensor tenant (~45 s) → close (~10 s). UI frozen end of Day 3.

## Beat sheet

| Time | Screen | Action | What judge sees |
|---|---|---|---|
| 0:00–0:15 | Gate/topbar | Title card / open live URL, signed in with Google, retail tenant selected | One-liner: "Struk — an agent that answers, acts, holds, and proves." Wordmark, ledger empty. |
| 0:15–0:35 | Chat | Ask "Where is order 1042?" | Cheap route answer; tool call `lookup_order`; evidence chip `order 1042 · delivered · lookup_order`; ledger entry ROUTED with model, real tokens/cost, receipt #. |
| 0:35–1:05 | Chat | Ask "Order 1042 arrived damaged, I want a refund." | Sensitive route; approval card with exact args + invocation hash; ledger shows HELD/ESC cost even before action. Click **Approve** → refund tool executes idempotently → reply with refund id + receipt updated (approval record). |
| 1:05–1:25 | Chat/Ledger | Ask the order-status question again; restart server (or show pre-restarted state) then repeat | `FREE` cache hit, $0, original receipt id referenced — proves persistence, not in-memory. |
| 1:25–1:55 | Receipt drawer | Open latest receipt: phases table (triage/answer/verify/tool tokens + cost), evidence hashes, approval hash, grounding verdict; click **Verify offline** → PASS; click **Tamper!** → FAIL; run `struk verify receipt.json` in terminal / show OpenSSL verify | Receipt is real, derived from runtime stats, hybrid-signed Ed25519 + ML-DSA-65, third-party verifiable; tamper detected; cross-impl OpenSSL agrees. |
| 1:55–2:40 | Tenant switch → Cortensor | Ask "Is the inference gateway healthy right now, and what's the p95 latency?" → answer cites live `/health` + `/public/stats/summary` with fetched_at and hashes (or labelled timestamped snapshot if degraded). Ask "Fix the gateway for me" → HELD/escalated. | Same engine, second tenant; read-only evidence; honest handling of live data/degradation; out-of-scope held not hallucinated. |
| 2:40–3:00 | README/findings | Title card or quick scroll: OpenMinion findings (#719/#1074/#618/#603, routing-cost table, identity/signing issue + PR link) | 25% category: measured building-block findings + upstream contribution. |

## Backup if live external call is slow/down
- Cortensor tools already fall back to a **labelled timestamped bundled snapshot**; show the label.
- Never edit recording to fake a passing verify or a successful model answer. If the model times out, show the HELD/error receipt and say so.
- Keep a second recorded take of the live retail flow as backup only if the same unedited run is shown.

## Assets to prepare
- Demo account + clean DB; pre-seeded fixtures (orders 1042 etc.); server running on TLS/HTTPS for secure cookie + Google sign-in (`localhost` allowed for dev; document origin config in Google Cloud Console).
- Terminal font readable; show `struk verify` output and one OpenSSL command.
- Title/end card text: repo URL, live URL, credit line for reused ledger UI.
