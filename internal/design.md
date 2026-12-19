# Design — Struk UI/UX

## 1. Principle

**One screen, two columns, one metaphor: the paper receipt.** Reuse the user's existing `solutiono1/receipts` UI (915-line `public/index.html`, vanilla JS/CSS) — sign-in gate, paper receipt mascot with tear animation, left chat column, right ledger column, clock, quick prompts, usage footer. Upgrade content, not framework. Visual identity: ink/paper/thermal-receipt feel, mono numerals, stamps (ROUTED / FREE / ESC / HELD), torn edges. No purple gradient AI slop, no emojis.

## 2. Screen map

- **Gate:** Google sign-in button + short line on what Struk does; first sign-in consent modal (what data stored, 13+ confirm, Terms/privacy/cookie links, no pre-ticked boxes). Links in footer.
- **Topbar:** wordmark `struk`, tenant switcher (`Retail desk` / `Cortensor`), account chip (Google avatar/name + menu: Privacy, Delete my data, Sign out), mute.
- **Chat column:** messages, quick prompts per tenant, input row. Bot messages can carry:
  - **Evidence chips** under the answer: claim → tool ref e.g. `order 1042 · delivered · tool:lookup_order` with supported/unsupported state.
  - **Approval card** when a write action requires approval: tool name, exact args (order, amount, reason), invocation hash short, **Approve** / **Deny** buttons, expiry note. On approve, card stamps APPROVED and tool result appears.
  - Hold message: stamp `HELD` with reason from structured triage; no fake answer.
- **Ledger column:** entries per turn: `#n · time`, model badge, status stamp, total cost; expandable per-phase breakdown (`+ triage`, `+ answer`, `+ verify`, `+ tool`), and a `receipt #…` link opening the Receipt Drawer. Footer: session/session usage totals, estimated flags.
- **Receipt drawer (Day 3):** paper-styled panel showing: receipt id, run id, tenant, created_at; decision (route/intent/confidence); phases table (model, tokens in/out, calls, cost); evidence list with hashes; approval record; grounding verdict/claims; integrity block (JCS, Merkle root, Ed25519 + ML-DSA-65 signatures, key id, manifest); buttons **Verify offline**, **Download JSON**, **Tamper!** (demo toggle that mutates one field client-side before verify — clearly labelled "demo tamper"). Verification result appears as PASS/FAIL stamp with reasons. Key manifest modal (key id, alg, created, rotated, status).
- **Cortensor tenant:** same layout; quick prompts about gateway health/p95/capacity; answers show fetched_at/source (live vs bundled snapshot) in evidence chips; out-of-scope request renders HELD.
- **Footer:** `Termi · Privacy · Cookies · Data deletion`, plus honest line "costs labelled est. are computed from a pricing table, not a bill" and "ledger UI adapted from our earlier build".

## 3. Status/label semantics

| Status | Meaning | UI stamp |
|---|---|---|
| `ROUTED` | Routine, cheap route answered | ROUTED (ink) |
| `ESCALATED` | Sensitive, strong route answered | ESC (red stamp) |
| `HELD` | Human needed / approval pending / triage failed safe | HELD (ink) |
| `CACHE_HIT` | Repeat routine, $0, original receipt referenced | FREE (green) |
| `CACHE_HIT_ESCALATED` | Repeat escalated, $0, original receipt referenced | FREE (green, escalated note) |

Costs: `exact` only when exact billing known; otherwise suffix `est.`. Zero for cached; held shows triage cost (work done still costed).

## 4. Day-by-day UI additions (matches plan.md)

- Day 1: existing UI wired to FastAPI; copy changes (OpenMinion run, no BTL, pricing note), `receipt #` line per entry, real stats-driven numbers. Sign-in gate functional.
- Day 2: approval card, evidence chips, cache badge with original receipt, tenant switcher, consent/age modal, cookie banner, footer legal links, delete account UI.
- Day 3: receipt drawer, verify/tamper, key manifest view, cost breakdown polish. **UI freeze end of Day 3.**
- Day 4: no UI changes except bug fixes; record demo.

## 5. Accessibility & responsiveness

- Keep semantic buttons, `aria-live` on chat, visible focus states, colour contrast on stamps, keyboard send (Enter) and approve/deny buttons reachable; responsive stacking on narrow screens (existing layout collapses chat/ledger vertically — verify during Day 1 wiring).

## 6. Copy guardrails

- Never say "quantum-safe AI", "100% accurate", "bank-grade", "guaranteed". Say what is verified: "hybrid-signed (Ed25519 + ML-DSA-65); verify offline with OpenSSL, and ML-DSA-65 cross-checked with PQClean/pqcrypto".
- Don't call the demo support desk a real merchant; fixtures labelled. Cortensor stats labelled live vs snapshot with timestamp.
- The wordmark changes from Receipts to **struk**; page title/favicon updated; README credit stays.
