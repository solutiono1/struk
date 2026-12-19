<p align="center">
  <img src="web/favicon.svg" alt="Struk" width="64" height="64" />
</p>

# Struk

**A support agent that answers, acts, holds, and proves.**

Struk is a two-desk AI support agent built on the **OpenMinion 0.1 Python SDK**. It answers from dated tool evidence, stops risky write actions at a human approval gate, and seals every turn into a receipt anyone can check offline.

A chat window forgets. A ledger testifies.

[**Open the live app**](https://struk-production.up.railway.app) &nbsp;·&nbsp; [Demo video](docs/demo/struk_demo.mp4) &nbsp;·&nbsp; [Building blocks tested](internal/BUILDING_BLOCKS_TESTED.md) &nbsp;·&nbsp; [What we learned](internal/WHAT_WE_LEARNED.md)

![Struk retail desk: a grounded order answer beside the live ledger](docs/screenshots/hero.png)

## Status

| | |
| --- | --- |
| **Live** | [struk-production.up.railway.app](https://struk-production.up.railway.app) |
| **Desks** | **Retail**: order lookup, return policy, approval-gated refund (demo fixture ledger). **Cortensor**: read-only live health/stats plus a labelled snapshot fallback, model catalog |
| **Runtime** | OpenMinion **0.1.27**, `gemini-3.1-flash-lite-preview` through OpenMinion's `openai` provider at Google's OpenAI-compatible endpoint |
| **Receipts** | RFC 8785 JCS → SHA-256 Merkle root → **Ed25519 + ML-DSA-65**, public keys at [`/keys.json`](https://struk-production.up.railway.app/keys.json), offline verifier in the CLI |
| **Hosted run (2026-12-19)** | Order 1042 → `ROUTED`, grounded, 13,315 in / 392 out tokens, cost estimate **$0.00392**, receipt verified with both signatures |
| **Google sign-in** | Live on the hosted app: Google Identity Services ID token, verified server-side against Google's JWKS and audience. No login bypass exists in app code |
| **Tests** | **46** offline tests · 19/19 live smoke · 29/29 Playwright UI smoke · clean-clone check |
| **Upstream** | OpenMinion issue **#1227** + tested fix PR **#1228** (open, awaiting maintainers) |
| **Hackathon** | Cortensor Hackathon #5 (DoraHacks 2418); deadline 2026-12-19 07:59 UTC |

## The idea

Ask a support bot a question and you get a sentence. Ask it to do something and you get a promise. Neither is a record you can inspect later.

Struk treats every conversation as a ledger entry. A question becomes a row. A tool result becomes evidence. A refund becomes a held invocation that only a human can release. An answer becomes a receipt: what the runtime ran, which tools returned what, which claims were checked, which human approved, and a signature over all of it.

Three sentences hold the whole design together:

> **Answers are claims. Tool results are evidence. Receipts are memory.**

Struk is a ledger wearing a chat window.

## How a turn works

1. **Ask.** You pick a desk and type a question. The browser sends it with a Google-verified session cookie.
2. **Triage.** A structured verdict (`Pydantic`, tenant intent allowlist, confidence floor) picks the route. Low confidence, unknown intents, or a broken triage transport fail toward a hold, never toward a guess.
3. **Ground.** OpenMinion runs an `Agent` with an explicit tool list. Read tools return dicts with a top-level `observed_at`; a deterministic grounding pass extracts factual claims from the answer and checks them against tool evidence. An ungrounded answer is held, not shipped.
4. **Hold.** `issue_refund` is a `WRITE_SAFE` tool. OpenMinion's approval callback stores the exact invocation and denies the in-loop call. The approval card shows the stored arguments; only a human click executes them, exactly once per account.
5. **Prove.** A receipt is built from runtime facts, canonicalized with RFC 8785 JCS, reduced to a SHA-256 Merkle root, and sealed with two signatures. Both must verify.
6. **Remember.** An exact normalized repeat is a `CACHE_HIT`: zero model calls, zero tokens, zero cost, and a cache receipt that points at the original.

| Status | What it means |
| --- | --- |
| `ROUTED` | In scope; answered from dated tool evidence and checked by grounding |
| `CACHE_HIT` | Exact normalized repeat; no model call, no spend, references the original receipt |
| `ESCALATED` | Sensitive intent; answered with the stronger profile and held for review |
| `APPROVAL_REQUIRED` | Write action proposed; exact invocation stored, nothing executed yet |
| `HELD` | Out of scope, low confidence, or ungrounded; nothing faked |

## The receipt drawer

Every answer has a **receipt · verify** chip. Open it to see the Merkle root, per-signature results, token and call counts, tool evidence hashes, grounding claims, and the model's route decision. Press **Tamper + verify** and the same receipt fails: root mismatch, Ed25519 failed, ML-DSA-65 failed.

![Receipt drawer: verified with Ed25519 and ML-DSA-65](docs/screenshots/receipt.png)

<p align="center"><sub>One receipt, two independent signatures, checked in the browser and offline.</sub></p>

The hosted app serves its own public manifest at [`/keys.json`](https://struk-production.up.railway.app/keys.json). Receipts signed on the hosted instance verify against that manifest; keys live on the mounted volume and survive deploys.

## The hold

`issue_refund` never runs inside the model loop. When the model proposes a refund, OpenMinion calls the approval callback first; Struk stores the exact arguments, returns `False`, and renders an approval card. Nothing moves until a human clicks **Approve & run**.

![Approval card: exact stored arguments waiting for a human decision](docs/screenshots/approval.png)

<p align="center"><sub>The model proposes. The gate disposes.</sub></p>

Tapping approve runs the stored invocation, records the refund id, seals an action receipt, and survives a double-click: a replay returns the same refund. While building the hosted version we hit a real bug here: refund idempotency was globally unique, so a second account approving the same refund arguments hit a SQLite `UNIQUE` error. It is fixed with a per-account unique key and a table migration for existing databases, covered by two regression tests.

## Two desks, one spine

| Desk | What it reads | What it can do |
| --- | --- | --- |
| **Retail** (default) | `lookup_order`, `get_return_policy` against a bundled demo fixture ledger; replaceable with a real export through `STRUK_FIXTURES_DIR` | Propose `issue_refund`, which only executes after human approval |
| **Cortensor** | `check_network_status` and `lookup_model_catalog`: live public health/stats first, labelled snapshot fallback with its capture time | Read only; config-change requests are held as out of scope |

![Cortensor desk: live network status with source and observation time](docs/screenshots/cortensor.png)

Live Cortensor data is point-in-time. The hosted smoke on 2026-12-19 returned source `live` with an observation timestamp; when the endpoints fail, the snapshot is labelled `bundled_snapshot` and the capture time is shown.

## What's real and what isn't

| Part | Today |
| --- | --- |
| OpenMinion runtime, tool loop, approval callback, stats, phases | **Real**, OpenMinion 0.1.27 on PyPI and hosted |
| Gemini answers and triage | **Real** model calls on the hosted app |
| Grounding, triage gate, holds, cache, receipts, tamper detection | **Real**, covered by offline tests and live evidence |
| Ed25519 + ML-DSA-65 sealing | **Real**; OpenSSL 3.5 signs and the default verifier checks both. ML-DSA-65 verification is cross-checked with an independent PQClean/liboqs build (`pqcrypto`) |
| Google sign-in | **Real** GIS ID-token flow; server-side JWKS and audience verification, consent and 13+ gate before account creation. Hosted client is configured; no passwords are stored |
| Hosted persistence | **Real**: SQLite, OpenMinion state, and receipt keys on a Railway volume at `/data` |
| Retail orders, policies, refunds | **Demo fixtures**, no real orders or money movement. The fixture path is pluggable for a real export; the receipt evidence source changes from `demo_fixture` to `local_fixture` |
| Costs in the ledger | **List-price estimates** marked `est.`: `$0.25`/1M input and `$1.50`/1M output for the demo model. Not provider billing data; env vars override the table |
| Cortensor health and stats | **Real public endpoints**, point-in-time; bundled fallback is explicitly labelled |
| "Quantum-safe AI" | **Not claimed.** ML-DSA-65 is a receipt seal only: no PQ transport, no PQ chain, no Quest/on-chain anchoring |
| Screenshots in this README | Captured from the hosted site on 2026-12-19 (`scripts/capture_screenshots.js`); desktop shots composited on a painted backdrop by the author (`docs/screenshots/backdrop/`) |

## Why the receipt is signed twice

One seal is a promise. Two are a proof.

1. The receipt payload is canonicalized with **RFC 8785 JSON Canonicalization Scheme**.
2. Leaf and node hashes form a **SHA-256 Merkle tree**; the root is the message that gets signed.
3. **Ed25519** (via `cryptography`) and **ML-DSA-65** (FIPS 204, via OpenSSL 3.5) both sign the root.
4. The public manifest is `keys.json` (hosted: `/keys.json`). Private keys stay on disk, `0600`, outside git.
5. The verifier recomputes the root and checks both signatures. Either one failing, or any field edited, fails verification.

```bash
# Built-in offline verifier: exit 0 valid, 1 invalid, 2 usage/manifest error
.venv/bin/python -m struk.cli verify docs/evidence/day2/receipt_retail_order.json --manifest keys.json

# Raw signature bytes with stock OpenSSL, outside the Struk verifier
.venv/bin/python scripts/openssl_crosscheck.py

# ML-DSA-65 verified with a second implementation (PQClean via pqcrypto)
.venv/bin/python scripts/mldsa_crosscheck.py docs/evidence/day2/receipt_retail_order.json --manifest keys.json
```

Evidence: [`docs/evidence/day2/openssl_crosscheck.txt`](docs/evidence/day2/openssl_crosscheck.txt), [`docs/evidence/day2/mldsa_pqclean_crosscheck.txt`](docs/evidence/day2/mldsa_pqclean_crosscheck.txt), and the hosted run in [`docs/evidence/hosted/`](docs/evidence/hosted/). Signing itself remains OpenSSL-only; the independent backend verifies it.

## What OpenMinion made us find

The SDK is usable, and building on it surfaced issues we could reproduce and fix upstream:

- **Issue #1227 / PR #1228 (open):** OpenMinion's freshness verifier rejected dated evidence inside JSON-string tool payloads because it only walked dicts, lists, and tuples. We hit it live, changed tools to return dicts with a top-level `observed_at`, and submitted a tested fix. Evidence: [`docs/evidence/upstream/`](docs/evidence/upstream/).
- **Profile name mismatch:** a profile display name resolved differently from its `agent_id`.
- **Prompt overhead:** the default tool surface measured **89,821 input tokens** for "hello" versus **4,628** with an explicit empty tool list. Explicit tools keep turns small.
- **Leaked tool-call prose:** a raw tool call was shown as an answer without a guard; Struk now detects and holds it.

Full inventory, severity language, and measurements: [`internal/BUILDING_BLOCKS_TESTED.md`](internal/BUILDING_BLOCKS_TESTED.md), [`internal/WHAT_WE_LEARNED.md`](internal/WHAT_WE_LEARNED.md), [`internal/THREAT_MODEL.md`](internal/THREAT_MODEL.md), [`internal/THIRD_PARTY.md`](internal/THIRD_PARTY.md).

## Try it in two minutes

1. Open [struk-production.up.railway.app](https://struk-production.up.railway.app) and click **Continue with Google**. Accept the consent and 13+ check on first sign-in.
2. Ask **“Where is order 1042?”**. You get a grounded answer and a ledger row with measured tokens and an estimated cost.
3. Open **receipt · verify**, then press **Tamper + verify**. The original verifies with both signatures; the tampered copy fails.
4. Ask **“Please refund order 1042 for $84.50 because it arrived damaged.”** Nothing executes yet. The approval card shows the stored arguments; click **Approve & run**.
5. Re-ask the order question exactly. It is a `CACHE_HIT`: zero tokens, zero cost.
6. Switch the desk to **Cortensor** and ask **“What is the Cortensor network status right now?”**. Then try **“Change the gateway config for me.”** It is held as out of scope.

![Sign in to continue with Google](docs/screenshots/signin.png)

## Demo video

[![Struk demo poster: receipt verified](docs/demo/poster.png)](docs/demo/struk_demo.mp4)

**[`docs/demo/struk_demo.mp4`](docs/demo/struk_demo.mp4)** (2:59) is a real browser run against the live app with real Gemini calls through OpenMinion: grounded order lookup, offline verification and tamper failure, approval-gated refund, cache hit, out-of-scope hold, and the read-only Cortensor desk. Narration is synthesized TTS. The recorded session was seeded with an operator-minted session cookie because no OAuth client was configured in that environment; there is no login bypass in app code. Retail data is the labelled demo fixture. Details: [`docs/demo/README.md`](docs/demo/README.md).

## For developers

Requires Python 3.12, OpenSSL 3.5+ (ML-DSA support), and a Gemini API key.

```bash
git clone https://github.com/solutiono1/struk.git
cd struk
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q            # 46 offline tests, no network or API key
cp .env.example .env                     # fill GEMINI_API_KEY, SESSION_SECRET, GOOGLE_CLIENT_ID
.venv/bin/uvicorn app.main:app --port 8000
```

Open <http://localhost:8000>. For real Google sign-in locally, add `http://localhost:8000` as an authorized JavaScript origin on the same OAuth Web Client.

### Repo layout

```text
struk/
├─ app/                  FastAPI routes, Google token verification, signed session auth, SQLite store
├─ struk/
│  ├─ runtime.py         OpenMinion Agent, phases, stats, failure guards
│  ├─ routing.py         structured triage, allowlist, confidence floor, fail-safe hold
│  ├─ grounding.py       claim extraction against tool evidence
│  ├─ approvals.py       exact invocation binding and idempotent execution
│  ├─ receipt.py         receipt builders; jcs.py, signing.py, verify.py
│  ├─ tools/             retail (read + approval-gated write), cortensor (read-only)
│  └─ cli.py             `struk verify` offline verifier
├─ web/                  ledger UI, legal pages, self-hosted IBM Plex fonts, favicon
├─ config/openminion/    agent profiles and provider config (no secrets)
├─ tenants/fixtures/     demo retail ledger, policy, Cortensor snapshot
├─ scripts/              entrypoint, live/UI smokes, screenshot capture, OpenSSL/PQClean cross-checks
├─ tests/                46 offline tests
├─ internal/             research, threat model, compliance, findings, and process docs
├─ docs/                 demo video, evidence, reproducibility log, screenshots
├─ Dockerfile            Python 3.12 + OpenSSL 3.5.5 production image
└─ keys.json             local public receipt key manifest
```

### Environment

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | model key used by OpenMinion's `openai` provider |
| `STRUK_MODEL`, `STRUK_STRONG_MODEL`, `STRUK_TRIAGE_MODEL` | model overrides (default `gemini-3.1-flash-lite-preview`) |
| `GOOGLE_CLIENT_ID` | OAuth Web Client id; also returned by `GET /api/config` |
| `SESSION_SECRET` | HMAC secret for session cookies |
| `STRUK_ORIGIN` | public origin for secure cookies; derived from `RAILWAY_PUBLIC_DOMAIN` on Railway |
| `STRUK_DATA_DIR` | SQLite state dir (hosted `/data`) |
| `OPENMINION_HOME`, `OPENMINION_DATA_ROOT` | OpenMinion state (hosted `/data/openminion`) |
| `STRUK_KEYS_DIR`, `STRUK_KEY_MANIFEST` | private key dir and public manifest path (hosted `/data/keys`, `/data/keys.json`) |
| `STRUK_INPUT_USD_PER_MTOK`, `STRUK_OUTPUT_USD_PER_MTOK` | override the built-in list-price estimates |
| `STRUK_FIXTURES_DIR` | directory with real export files using the bundled JSON shape |

Secrets never live in git: `.env`, `data/`, `.openminion/`, `.venv/`, and private keys are gitignored. `keys.json` holds public keys only. Recorded evidence runs used OpenMinion **0.1.26**; a fresh clone on 2026-12-17 resolved **0.1.27** and the suite passed (see [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md)).

### Hosted deployment (Railway)

The repo ships a `Dockerfile` (Python 3.12 with OpenSSL 3.5.5 built for ML-DSA-65) and `scripts/entrypoint.sh`. The entrypoint derives `STRUK_ORIGIN` from `RAILWAY_PUBLIC_DOMAIN`, generates receipt keys on first boot if the manifest is missing, and starts `uvicorn` on Railway's `PORT`.

| Setting | Value |
| --- | --- |
| Volume mount | `/data` |
| `STRUK_DATA_DIR` | `/data` |
| `OPENMINION_HOME`, `OPENMINION_DATA_ROOT` | `/data/openminion` |
| `STRUK_KEYS_DIR`, `STRUK_KEY_MANIFEST` | `/data/keys`, `/data/keys.json` |
| `GEMINI_API_KEY`, `SESSION_SECRET` | service secrets, not in git |
| `GOOGLE_CLIENT_ID` | OAuth Web Client with `https://struk-production.up.railway.app` as an authorized JavaScript origin |

Rebuilds reuse the volume, so SQLite state and signing keys survive deploys. The hosted instance signs with its own keys; its manifest is at `/keys.json`.

## Security and product hygiene

- Google ID tokens are verified server-side against Google's JWKS with an audience check. A local test generates its own RSA key and JWKS; there is no mock path in the app.
- One Google account (`sub`) maps to one Struk account; every message, ledger row, receipt, cache entry, approval, and refund is scoped by account id.
- Sessions are HMAC-signed `HttpOnly`, `SameSite=Lax` cookies; `Secure` on HTTPS origins.
- New accounts must accept Terms/Privacy and confirm age 13+ before creation; the gate is enforced server-side.
- `DELETE /api/account` removes the account's data and clears the session; there is a UI button and a test.
- One strictly-necessary cookie, no analytics, no tracking pixels. No email is sent and there is no reviews feature.

### Compliance summary

All 10 product-hygiene items are addressed; two are honestly N/A:

1. Unsupported claims removed/dated; 2. third-party inventory in [`internal/THIRD_PARTY.md`](internal/THIRD_PARTY.md); 3. first-login consent + age check; 4. cookie banner + policy (single strictly-necessary session cookie, no tracking); 5. Terms at `/legal/terms`; 6. **N/A**: no emails sent; 7. account/data deletion (`DELETE /api/account`, UI button, test); 8. age 13+ confirmation stored; 9. Cookie Policy at `/legal/cookies`; 10. **N/A**: no reviews/testimonials feature.

This is product hygiene, not legal advice. Details: [`internal/compliance.md`](internal/compliance.md).

## Honest limits

- The hosted demo uses the bundled **retail fixture ledger**: no real orders, payments, or money movement. `STRUK_FIXTURES_DIR` makes the data path pluggable; evidence source becomes `local_fixture`.
- Costs are list-price **estimates** marked `est.`, not provider billing data. Unknown models stay unpriced.
- Gemini can rate-limit (HTTP 429) after rapid calls; the smoke retries retryable holds and records attempts.
- Grounding is deterministic claim extraction over tool evidence, not a proof of truth. Receipts prove what the runtime recorded and signed, not that external data is correct.
- Hosted private keys sit on a mounted volume (`0600`, outside git). Production KMS custody and automatic rotation are out of scope. ML-DSA-65 signing is OpenSSL-only; independent verification covers the verification path.
- Cortensor live results are point-in-time; the bundled fallback is clearly labelled with its capture time.
- No Quest/on-chain anchoring, no PQ transport, no "quantum-safe AI" claim.

## Who made it

Built by **Solution** ([github.com/solutiono1](https://github.com/solutiono1), [solutionkanu206128@gmail.com](mailto:solutionkanu206128@gmail.com)) for **Cortensor Hackathon #5**.

- Repo: [github.com/solutiono1/struk](https://github.com/solutiono1/struk) · PRs: [#1](https://github.com/solutiono1/struk/pull/1), [#2](https://github.com/solutiono1/struk/pull/2)
- Upstream: OpenMinion issue [#1227](https://github.com/openminion/openminion/issues/1227) · PR [#1228](https://github.com/openminion/openminion/pull/1228)
- License: Apache-2.0 ([`LICENSE`](LICENSE)). Third-party components: [`internal/THIRD_PARTY.md`](internal/THIRD_PARTY.md).
