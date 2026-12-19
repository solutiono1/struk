# Threat Model

Scope: the Struk demo web app (`app/`, `struk/`, `web/`), its local SQLite state, receipt signing keys, and its external interactions (Google sign-in, Gemini via OpenMinion, public Cortensor endpoints). This is a hackathon demo threat model, not a certification.

## 1. Assets and security goals

| Asset | Goal |
|---|---|
| User accounts, chats, ledger rows, receipts, cache, approvals | Confidentiality between Google accounts; integrity; deletion on request |
| Receipt contents and signatures | Integrity/authenticity: any modification detectable offline by a third party holding `keys.json` |
| Approval record for `issue_refund` | Only an explicit human approve for the exact stored invocation executes once |
| Receipt signing private keys (`data/keys/*`) | Confidentiality; compromise allows forging receipts for that key id |
| Model/provider credentials (`GEMINI_API_KEY`, `SESSION_SECRET`) | Confidentiality; never in repo or browser |
| Cortensor public data | Correct labelling of live vs bundled snapshot; no fabricated live claim |

## 2. Trust boundaries and adversaries

1. **Unauthenticated internet user → FastAPI.** Can call public routes, attempt session forgery, CSRF, input abuse, path traversal, brute force.
2. **Authenticated user / browser → app.** Could try to read another account's data, approve someone else's action, replay approvals, inject prompts through chat or tool output.
3. **App → model provider (Gemini via OpenMinion).** Chat text and tool results leave the host; provider/network can fail, rate-limit, or return manipulated/injected content.
4. **App → public Cortensor endpoints.** External JSON is untrusted input; endpoints may be down, slow, or return malformed/incorrect data.
5. **App → local disk/OpenSSL CLI.** Local compromise can read SQLite and private keys; shell invocation must not take attacker-controlled flags/paths.
6. **Verifier (third party) → `receipt.json` + `keys.json`.** Untrusted receipt JSON must be parsed and verified without executing anything, and any tamper must fail closed.

Out of scope for this demo: host/OS compromise, malicious Google, malicious certificate authority, browser 0-days, side channels, legal compliance certifications, real payment/refund rails, multi-node deployment, key HSM/KMS custody, automatic key rotation scheduling.

## 3. Threats, mitigations, residual risks

| Threat | Mitigation in code | Residual risk / limitation |
|---|---|---|
| Account takeover via forged Google token | Server verifies Google ID token RS256 signature against JWKS, checks issuer/audience/expiry (`app/auth.py`); no bypass path | Real browser flow not live-tested here; depends on correct `GOOGLE_CLIENT_ID` and Google JWKS availability |
| Session cookie theft/forgery | HMAC-SHA256 signed cookie, `HttpOnly`, `SameSite=Lax`, `Secure` on HTTPS origins, expiry; secret from env | No server-side session revocation list; rotating `SESSION_SECRET` invalidates all sessions; XSS on the page could act as user |
| Cross-account data access (IDOR) | Every store query filters by `account_id`; receipt/approval/cache endpoints scope by account; tests cover receipt and cache isolation | Missing one future endpoint would need review; no row-level security beyond app code |
| CSRF on state-changing routes | SameSite=Lax cookie; JSON POST/DELETE from same origin; no state change on GET | No explicit CSRF token; cross-site form POST is mitigated by SameSite/JSON content type but worth hardening for production |
| Prompt injection to bypass scope or approval | Tenant intent allowlist + triage hold; `issue_refund` handler fails closed and never executes in-loop; human approval only from UI/API; grounding checks claims against tool evidence | Model can still be socially engineered within scope; grounding is deterministic and not a proof of truth; approval UI human may not read args carefully |
| Double refund / replay of approval | Approval row has status; execution idempotent by invocation hash (`get_refund_by_key`), replay returns same result; unique DB row; live replay tested; denied/expired never execute | Refund is a fictional fixture; real payment integration would need transactional external idempotency keys |
| Approval IDOR | Approval lookup constrained by `account_id`; approve executes stored exact args, not client-supplied args | No separate approver role in demo; account owner is approver |
| Receipt tampering | SHA-256 Merkle root over JCS sections; Ed25519 + ML-DSA-65 signatures cover root; verifier fails closed on mismatch, missing signature, wrong key id, malformed input; UI tamper tested | Both algorithms verify with same host libraries (Ed25519 `cryptography`, ML-DSA OpenSSL CLI); OpenSSL/`cryptography` compromise breaks verification; no external cross-impl check |
| Forged receipt with attacker key | Verifier uses trusted supplied `keys.json` and reports `key_id`/manifest version; key id checked against manifest algorithm | User must obtain `keys.json` over a trusted channel; demo manifest is in repo. Rotation/revocation lists are minimal (`status` field) |
| Private key disclosure | Keys in gitignored `data/keys/`, 0600; repo only has public `keys.json`; secret scan performed | Local file keys are not HSM-protected; host compromise exposes signing ability |
| Answer hallucination | Answers instructed to use tools; deterministic grounding checks numbers/dates/order ids/status/time claims against tool evidence; failure holds turn | Claims without checkable tokens (qualitative prose) can still be wrong; grounding extraction is heuristic |
| Tool-result / external data injection | Cortensor JSON normalized to selected fields; snapshot fallback labelled; tool outputs treated as evidence not instructions; out-of-scope held | If public stats are wrong, receipt faithfully records wrong evidence; no independent truth source |
| Malicious receipt file / DoS | JSON parsed as data, no code execution; verification failures return error JSON/exit 2 | No explicit size cap on uploaded receipt/body in demo; production should add limits |
| Path traversal / arbitrary file read | `/legal/{page}` allowlist; `/fonts/{name}` allowlist; `/api/receipts/{id}` DB-only; Playwright/UI not exposed | Static server is minimal; keep allowlists when adding assets |
| Shell/argument injection to OpenSSL | Fixed argv arrays, tempfile paths, `subprocess.run(..., shell=False)` in signing helper | Requires `openssl` binary on PATH; local PATH compromise out of scope |
| Secret leakage in logs/repo | Secrets only from env; `.env`/`data/`/`.openminion/`/private keys gitignored; public repo scanned for keys; receipts use pseudonymous `account_ref` and answer hashes, not raw chat | Provider sees raw prompt/tool context by design; error messages could include provider text; logs are local |
| Unauthorised data retention | Delete account endpoint removes account, sessions, messages, ledger, receipts, cache, approvals, refunds and clears cookie; Privacy page matches | Backups/logs are not managed in demo; process memory may retain recent data until restart |
| Abuse / cost exhaustion | Input length validation; timeouts on runtime/Cortensor; per-account cache; rate limits not implemented | No per-account/IP rate limiting in demo; a public deployment should add quota/rate limiting and provider spend caps |
| Dependency / supply chain | Small direct dependency set; versions recorded in `THIRD_PARTY.md`; OpenMinion Apache-2.0 | No lockfile/hash pinning in repo for transitive Python deps yet; reproducible install should pin hashes for production |
| XSS in UI | Model text rendered with DOM text nodes / escaping helpers in `web/index.html`; no `eval`/inline HTML from model observed; CSP not set | No full CSP header; self-hosted fonts remove external font call; Google GIS script remains required for sign-in; add CSP before public deployment |
| Insecure transport | App supports HTTPS origin detection (`Secure` cookie) | Demo runs HTTP on localhost; production must terminate TLS and set `STRUK_ORIGIN` |

## 4. Receipt threat model in one paragraph

A Struk receipt is evidence that **this runtime recorded these inputs, decisions, tool outputs, and approvals at this time**, sealed by keys listed in `keys.json`. It is not a proof that the model's answer is true, that the external data was accurate, that the signer's host was uncompromised at signing time, or that a blockchain/notary attested it. Verification proves: content matches the Merkle root, root matches both signatures, signatures match trusted public keys. Anything beyond that requires trusting the operator, the model provider, and the data sources.

## 5. Production hardening checklist (not implemented here)

- Real OAuth live test + CSP and security headers review (including script-src for Google GIS).
- Per-account/IP rate limits and request size limits.
- Server-side session revocation and CSRF tokens.
- KMS/HSM-backed keys, published rotation/revocation policy, independent ML-DSA implementation check.
- Encrypted backups, retention policy, and log redaction.
- Dependency lock/hash pinning and automated vulnerability scanning.
- Monitoring/alerting for approval anomalies and provider errors.
