# Decision log (ADR)

Newest entries at the bottom. Format: date — decision — why — alternatives rejected.

## 2026-12-14 — D1: Do not submit `solutiono1/receipts` as-is
- Express/Node + BTL gateway, no OpenMinion, no tests, no license, wrong hackathon story. Rejected.
- Kept: UI, receipt/ledger metaphor, fail-safe orientation, pricing honesty.

## 2026-12-14 — D2: Rebuild backend in Python/FastAPI behind the existing UI
- OpenMinion is Python-only. Keep the same route paths and response field names so `public/index.html` is ~90% reusable. Node/Express and BTL gateway dropped.
- Rejected: forking Node project or running a second sidecar service.

## 2026-12-14 — D3: New repo, credited reuse (not a GitHub fork)
- New repo `solutiono1/struk`; README states ledger UI adapted from the user's own earlier BTL Runtime build. Avoids a repo history that says "Built for the BTL Runtime Hackathon" with a competing gateway.
- Rejected: fork/rename of `solutiono1/receipts`; also rejected discarding its UI.

## 2026-12-14 — D4: Product = Path A + Path B merged
- Routing ledger UX (Path A) + claim-level grounding and verifiable receipts (Path B), in one engine and one UI.
- Differentiation vs Guard/Sentinel/consensus verifiers: claim → specific tool result refs; receipt built from runtime facts (run_id, stats, tool calls, approvals), hashed + hybrid-signed + offline-verifiable; approval-gated write with idempotency; per-phase cost attribution exposing the fixed prompt cost.

## 2026-12-14 — D5: PQC scope = seal only, honest terms
- Hybrid Ed25519 + ML-DSA-65 over SHA-256 Merkle root; RFC 8785 JCS; key manifest with rotation; offline `verify`; OpenSSL cross-check. No "quantum-safe AI", no PQ transport, no PQ-chain story. EVM anchor is optional stretch and never called PQC.
- Verified OpenSSL 3.5.5 ML-DSA-65 works; `cryptography` here lacks ml_dsa. Independent verification added with PQClean/`pqcrypto`; signing remains OpenSSL-only.

## 2026-12-14 — D6: Provider-agnostic, Gemini first
- Demo uses Gemini via OpenMinion `openai` provider at Google's OpenAI-compatible base URL. Portal is degraded (45% success 24h, 401 without key) and has no access key here; Portal supported as config switch only if a key exists. Document Portal reliability as a finding, never a dependency.
- Re-verify the actual model id at runtime (config currently says `gemini-3.1-flash-lite-preview`; earlier working note said `gemini-3.5-flash-lite`). Choose whichever answers with tool calling and record measured latency.

## 2026-12-15 — D7: Both tenants, retail first
- Build retail support desk and Cortensor network assistant on one engine. Retail is primary demo/default because it exercises tools + approval hold + cache + grounding + verification in a legible scenario (~2 min). Cortensor tenant is secondary (~45 s), read-only with live health/stats + timestamped snapshot fallback. No fake write tool for Cortensor tenant.

## 2026-12-15 — D8: Name = Struk; repo = solutiono1/struk
- Struk = Indonesian for a (paper) receipt slip; matches UI metaphor, short, product-like. Runner-up Sanad (trust/document connotation). Brand spelled `Struk` (title case), package `struk`, repo lowercase.

## 2026-12-15 — D9: Google sign-in only; no bypass flag in app code
- One Google account = one isolated account (conversation, ledger, cache namespace, receipts). Tests mock the Google verifier; no DEMO_MODE backdoor in production app. First sign-in requires consent + 13+ confirmation (age threshold aligned to 13+ in later note).

## 2026-12-15 — D10: 10 compliance/professionalism items in scope
- See `compliance.md`. Two are N/A (no emails sent, no reviews exist) and are documented rather than faked.

## 2026-12-15 — D11: Git authorship + PR flow
- Only author/contributor: `Solution <solutionkanu206128@gmail.com>` / GitHub `solutiono1`. No AI co-author trailers, no other committer. Phase branch → commit → push → open PR after each successful phase; **merge only on user's explicit go**. Never merge or push to main ourselves after base.

## 2026-12-15 — D12: Docs in `internal/` are the persistent brain
- All agreed facts, plan, architecture, decisions, findings and handoff live as Markdown under `internal/`, updated after every phase/session so a new agent can resume by reading them first. Public-facing docs live in `docs/` (Building Blocks Tested, What We Learned, Threat Model).

## 2026-12-15 — D13: License = Apache-2.0 (planned)
- Consistent with OpenMinion's license; add `LICENSE` and NOTICE-style attribution in README before public push.


## 2026-12-17 — D14: Tools return plain dicts, not JSON strings
- OpenMinion freshness verifier reads top-level `observed_at` in tool result data; JSON-string payloads triggered intermittent missing-evidence holds. Dict returns with top-level `observed_at`/`source` fixed it. Grounding extractor still accepts legacy nested JSON strings. Evidence: `live_day2_summary_run1.json` vs final summary.

## 2026-12-17 — D15: Age confirmation = 13+
- Align UI consent modal, Privacy §7, and compliance checklist on 13+ (COPPA-style threshold). Earlier 18+ wording in compliance was stale; no under-13 accounts.

## 2026-12-17 — D16: Self-host IBM Plex fonts
- Bundle WOFF2 files under `web/fonts/` + allowlisted `/fonts/{name}` route to avoid external font requests and keep Privacy claim ("only third-party browser script is Google Identity Services") true.

## 2026-12-17 — D17: Upstream fix target = freshness verifier JSON-string parsing
- File issue + substantive fix PR on OpenMinion 0.1.26: parse JSON-string tool payloads in `_contains_dated_evidence` so valid dated evidence is not rejected; add regression tests. Keep profile-name mismatch (F7) and missing signing primitives (F6) as documented findings/secondary fix candidates.
