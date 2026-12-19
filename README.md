# Struk

**An AI support agent that answers, acts, holds, and proves.**

Struk is a working, two-tenant support desk built on the **OpenMinion 0.1 Python SDK** for **Cortensor Hackathon #5**. Every turn produces a receipt derived from runtime facts: which route and model ran, what the runtime measured, which tool evidence backs the answer, whether a human approved an action, and a hybrid-signed receipt a third party can verify offline.

- **Retail tenant (default, demo fixtures):** order lookup, return policy, and an approval-gated, idempotent refund.
- **Cortensor tenant (read-only):** live gateway health / 24h stats with a labelled timestamped snapshot fallback, plus model catalog.
- **Honest failure handling:** out-of-scope, low-confidence, ungrounded, and unapproved actions are held, never faked.

> Status (2026-12-19): hosted at **https://struk-production.up.railway.app** (Docker image: Python 3.12 + OpenSSL 3.5, persistent volume for SQLite and receipt keys). Hosted live run from 2026-12-19: order 1042 → `ROUTED`, grounded answer, 13,315 in / 392 out tokens, cost estimate `$0.00392`, receipt verified with Ed25519 + ML-DSA-65. Real Google OAuth browser sign-in requires a `GOOGLE_CLIENT_ID` with the hosted origin authorized; see [Authentication](#authentication-and-account-isolation). No claim here goes beyond code, tests, or recorded evidence under [`docs/evidence/`](docs/evidence/).

## Demo video (2:59, real live run)

[![Struk demo poster — receipt verified](docs/demo/poster.png)](docs/demo/struk_demo.mp4)

▶ **[`docs/demo/struk_demo.mp4`](docs/demo/struk_demo.mp4)** — real browser run against the live app with real Gemini calls via OpenMinion: grounded order lookup, offline receipt verification + tamper failure, approval-gated refund, cache hit, out-of-scope hold, and the read-only Cortensor desk. See [`docs/demo/README.md`](docs/demo/README.md) for the timestamped beat sheet and disclosures: narration is **synthesized TTS**; the browser session was seeded with an operator-minted session cookie (no app bypass) because no live Google OAuth client was configured in the recording environment; retail data is labelled demo fixtures.

## Quickstart (reproducible)

Requires Python 3.12, `openssl` 3.5+ (ML-DSA support), and a Gemini API key.

```bash
git clone https://github.com/solutiono1/struk.git
cd struk
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"        # or: uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest -q             # 44 offline tests (clean-clone log: docs/REPRODUCIBILITY.md)
cp .env.example .env                      # fill GEMINI_API_KEY, SESSION_SECRET, GOOGLE_CLIENT_ID
.venv/bin/uvicorn app.main:app --port 8000
```

Open <http://localhost:8000>. For **real Google sign-in**, create an OAuth 2.0 Web Client in Google Cloud Console with `http://localhost:8000` as an authorized JavaScript origin, set `GOOGLE_CLIENT_ID`, and keep `SESSION_SECRET` stable.

## Hosted deployment (Railway)

Live URL: **https://struk-production.up.railway.app**

The repo includes a `Dockerfile` (Python 3.12, OpenSSL 3.5.5 built for ML-DSA-65) and `scripts/entrypoint.sh`. The entrypoint derives `STRUK_ORIGIN` from `RAILWAY_PUBLIC_DOMAIN`, generates receipt signing keys on first boot if the manifest is missing, and starts `uvicorn`.

Railway service settings used:

| Setting | Value |
|---|---|
| Volume mount | `/data` |
| `STRUK_DATA_DIR` | `/data` |
| `OPENMINION_HOME`, `OPENMINION_DATA_ROOT` | `/data/openminion` |
| `STRUK_KEYS_DIR` | `/data/keys` |
| `STRUK_KEY_MANIFEST` | `/data/keys.json` |
| `GEMINI_API_KEY`, `SESSION_SECRET` | service secrets (not in git) |
| `GOOGLE_CLIENT_ID` | Google OAuth Web Client id whose authorized JavaScript origin includes `https://struk-production.up.railway.app` |

The hosted instance generates its own receipt key pair on the volume; its public manifest is served at **https://struk-production.up.railway.app/keys.json**. Receipts created on the hosted instance verify against that manifest (not the repo's local `keys.json`). Rebuilds reuse the volume, so keys and SQLite state survive deploys.

### Local demo without a Google OAuth client

The app has **no login bypass**. For local smoke/recording only, operator scripts seed a temp DB account and mint a normal signed session cookie with `SESSION_SECRET` (exactly what `/api/auth/verify` does after Google verification):

```bash
export GEMINI_API_KEY=... SESSION_SECRET=... STRUK_KEYS_DIR="$PWD/data/keys"
export STRUK_DATA_DIR=/tmp/struk-demo OPENMINION_HOME=/tmp/struk-demo/openminion OPENMINION_DATA_ROOT=/tmp/struk-demo/openminion
rm -rf /tmp/struk-demo
.venv/bin/python - <<'PY' > /tmp/struk-cookie.txt
from app import store
from app.auth import create_session_token
from struk.settings import get_settings
s = get_settings()
store.init_db(s.db_path)
a = store.upsert_account(s.db_path, google_sub="local-demo", email="demo@struk.local", name="Demo", picture=None, consent=True, age_confirmed=True)
print(create_session_token(a["id"], s.session_secret))
PY
.venv/bin/uvicorn app.main:app --port 8000
# In a browser devtools console on localhost: document.cookie = "struk_session=" + <cookie> + "; path=/"
```

`scripts/smoke_day2_live.py` and `scripts/ui_smoke_live.js` do this automatically in temp dirs and never touch app code.

## Environment

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | model key used by OpenMinion's `openai` provider (`config/openminion/agents.json`) |
| `STRUK_MODEL` | optional model override (default `gemini-3.1-flash-lite-preview`) |
| `GOOGLE_CLIENT_ID` | Google OAuth Web Client id, also returned by `GET /api/config` |
| `SESSION_SECRET` | HMAC secret for session cookies; required for a live server |
| `STRUK_DATA_DIR` | SQLite state dir (default `./data`; dirs `0700`, DB `0600`) |
| `OPENMINION_HOME`, `OPENMINION_DATA_ROOT` | project-local OpenMinion state (default `./.openminion`) |
| `STRUK_KEYS_DIR` | receipt private-key dir (default `./data/keys`; must match repo `keys.json` for signing) |
| `STRUK_INPUT_USD_PER_MTOK`, `STRUK_OUTPUT_USD_PER_MTOK` | optional override for the built-in list-price estimates (`gemini-3.1-flash-lite-preview`: $0.25/$1.50 per 1M tokens). Shown as `est.`, not billing data; unknown models stay unpriced |
| `STRUK_FIXTURES_DIR` | optional directory with real export files using the bundled JSON shape (`retail_orders.json`, `return_policy.json`, `cortensor_snapshot.json`); default `tenants/fixtures` |
| `STRUK_KEY_MANIFEST` | path to the public key manifest served at `/keys.json` (default repo `keys.json`; deployed `/data/keys.json`) |

Secrets are never committed; `.env`, `data/`, `.openminion/`, `.venv/`, and private keys are gitignored. `keys.json` contains only public keys. Recorded evidence runs used OpenMinion **0.1.26**; a fresh clone on 2026-12-17 resolved **0.1.27** from PyPI and all 44 offline tests still passed (see [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md)).

## What works

| Area | Implementation | Evidence |
|---|---|---|
| OpenMinion runtime | `struk/runtime.py` creates an `Agent` per tenant with explicit tools, captures `run_id`, session, stats, phases, tool events; guards failures and leaked tool-call prose | `docs/evidence/day1/`, `docs/evidence/day2/` |
| Tenant tools | `struk/tools/retail.py`: `lookup_order`, `get_return_policy` (`READ_ONLY`), `issue_refund` (`WRITE_SAFE`, approval-gated); `struk/tools/cortensor.py`: `check_network_status` (live + snapshot fallback), `lookup_model_catalog` | 44 offline tests + live smoke |
| Structured triage | `struk/routing.py`: Pydantic `TriageVerdict`, tenant intent allowlist, confidence threshold, fail-safe hold, strong profile for sensitive intents; degrades to agent loop if triage transport fails | `tests/test_day2.py`, live summary |
| Approval hold | OpenMinion `approval_callback` stores exact invocation args and returns `False`; only `POST /api/approvals/{id}` with human approve runs `issue_refund_impl`, idempotent by invocation hash. Deny/expire never executes | live refund: `rf_9d65e54e927f4d6cb9e21407d81f1991`, replay returned same refund, one DB row |
| Grounding | `struk/grounding.py`: deterministic claim extraction checked against tool evidence (dicts + legacy JSON strings); ungrounded answer held; ISO date/time parts matched | order answer: 4 claims checked; `tests/test_day2.py` |
| Persistent cache | SQLite per account + tenant + normalized question hash; survives restart; hit costs 0 tokens and references original receipt | live cache hit, `test_exact_cache_hit_skips_model_and_survives_restart` |
| Hybrid-signed receipts | `struk/{receipt,jcs,signing,verify}.py`: RFC 8785 JCS → SHA-256 Merkle root → Ed25519 (`cryptography`) + ML-DSA-65 (OpenSSL 3.5 CLI); public `keys.json`; offline CLI/API verify; tamper detection | 4 receipt JSONs in `docs/evidence/day2/`; original verifies, tampered fails Merkle root + both signatures |
| UI | `web/index.html`: ledger, tenant selector, quick prompts, approval cards, evidence/cache/grounding chips, receipt drawer verify/tamper/download, usage, consent/13+ modal, cookie banner, legal links, delete account | 29/29 Playwright checks, 10 screenshots in `docs/evidence/day2/ui/` |

### Live smoke results (2026-12-17)

`docs/evidence/day2/live_day2_summary.json` — **ok: true, 19/19 checks** (single-attempt routes):

| Step | Status | Measured |
|---|---|---|
| "Where is order 1042?" | ROUTED | "Order 1042 was delivered on 2026-12-10 to the front desk." · 13,226 in / 418 out · 6 LLM calls (1 triage + 5 answer/verify) · `lookup_order` evidence `demo_fixture` · grounding passed |
| Normalized repeat `"  where is   ORDER 1042? "` | CACHE_HIT | 0 tokens / 0 calls / 0 cost; references original receipt |
| Refund request for order 1042 | APPROVAL_REQUIRED | $84.50 · 6,606 in / 318 out · 4 calls · no refund issued yet |
| Human approves exact invocation | APPROVED | `rf_9d65e54e927f4d6cb9e21407d81f1991` · replay same refund, one DB row · action receipt verifies · fixture mode |
| "Do my taxes" | HELD | `out_of_scope` at triage, no tool |
| Cortensor gateway health + p95 | ROUTED | evidence `check_network_status · live`, observed `2026-12-17T00:24:32.703337+00:00` · 12,966 in / 815 out · 6 calls; point-in-time data: state incident, 24h success 46.87% (299/638), p50 23.516s, p95 436.66s, 11 sessions |
| Verify original / tampered receipt | ok / fail | original: both signatures + root match; tampered `status`→`ESCALATED`: root mismatch + Ed25519 + ML-DSA-65 failures |

The failed pre-fix run is preserved in `docs/evidence/day2/live_day2_summary_run1.json`: tools returned JSON strings and OpenMinion's freshness verifier rejected their dates (see findings below). Tools now return dicts with top-level `observed_at`; `docs/evidence/day2/live_day2_summary.json` is the post-fix run.

## Receipts and offline verification

Each receipt (`struk.receipt/1`) contains runtime facts and hashes, not raw chat text: receipt id, tenant, pseudonymous account ref, run/session facts, decision, phases (tokens/calls/model), usage, evidence (tool name, args hash, result hash, source, observed time), grounding claims, approval/action record for action receipts, cache reference, answer SHA-256, and `integrity` (`canonicalization: RFC8785-JCS`, Merkle root, signature list, manifest version).

`struk/signing.py` seals the JCS-canonical payload's SHA-256 Merkle root with **Ed25519 + ML-DSA-65**; both must verify. ML-DSA-65 is used only as a receipt seal — this is **not** a claim of "quantum-safe AI", PQ transport, or PQ chain cryptography.

```bash
# Built-in offline verifier (exit 0 valid, 1 invalid, 2 usage/manifest error)
.venv/bin/python -m struk.cli verify docs/evidence/day2/receipt_retail_order.json --manifest keys.json
# or: .venv/bin/struk verify <receipt.json> --manifest keys.json
```

The verifier recomputes the Merkle root, checks Ed25519 via `cryptography`, checks ML-DSA-65 via `openssl pkeyutl -verify`, and reports per-signature results. Signing and the default verifier use OpenSSL. We also cross-check the raw signature bytes outside the Struk verifier with stock `openssl pkeyutl -verify` (`scripts/openssl_crosscheck.py`) and verify the OpenSSL-produced ML-DSA-65 signature with an independent **PQClean/liboqs** implementation via `pqcrypto` (`scripts/mldsa_crosscheck.py`, optional `pq` extra). Both checks verify the original receipt and reject the tampered copy; evidence: [`docs/evidence/day2/openssl_crosscheck.txt`](docs/evidence/day2/openssl_crosscheck.txt), [`docs/evidence/day2/mldsa_pqclean_crosscheck.txt`](docs/evidence/day2/mldsa_pqclean_crosscheck.txt). Signing itself remains OpenSSL-only.

Key layout: `keys.json` is the public manifest (`ed25519-2026-12`, `ml-dsa-65-2026-12`, `manifest_version: 1`); private keys live in gitignored `data/keys/` (0600) and are generated by `python -m struk.signing --init`. Rotation is represented by key ids/`status` in the manifest; an automatic re-sign job is not included.

## Architecture

```text
Browser (web/index.html, vanilla JS, self-hosted IBM Plex fonts)
  │  Google Identity Services sign-in only
  ▼
FastAPI app/main.py ── HMAC session cookie, account isolation, security headers
  ├─ /api/chat
  │    ├─ exact cache lookup (SQLite, per account+tenant, normalized question)
  │    ├─ struk/routing.py: structured triage → route / hold / strong profile
  │    ├─ struk/runtime.py: OpenMinion Agent(tools=tenant tools)
  │    │     ├─ @tool READ_ONLY / WRITE_SAFE (struk/tools/*)
  │    │     ├─ approval_callback → store pending invocation, return False
  │    │     └─ result.stats → per-phase tokens/calls
  │    ├─ struk/grounding.py: claims vs tool evidence → pass or hold
  │    └─ struk/receipt.py + signing.py: receipt v1, JCS, Merkle root, hybrid sign
  ├─ /api/approvals/{id} → approve/deny stored exact invocation; idempotent execute
  ├─ /api/receipts/{id}[/verify], /api/verify, /keys.json
  └─ /api/usage, /api/account, /legal/{terms,privacy,cookies}, /fonts/{name}
app/store.py: SQLite accounts, sessions, messages, ledger, receipts, cache, approvals, refunds
tenants/fixtures/: retail orders/policy, Cortensor snapshot (fallback)
```

Design details live in [`internal/architecture.md`](internal/architecture.md); product decisions and truth boundaries in [`internal/truth.md`](internal/truth.md) and [`internal/decisions.md`](internal/decisions.md).

## Authentication and account isolation

- Google ID tokens are verified server-side against Google's JWKS with an audience check (`app/auth.py`). Tests generate a local RSA key/JWKS; no mock path exists in the app.
- One Google account (`sub`) maps to one Struk account. Sessions are HMAC-signed, `HttpOnly`, `SameSite=Lax` cookies; `Secure` is set for HTTPS origins.
- New accounts must accept Terms/Privacy and confirm age 13+ (`consent_at`, `age_confirmed_at`) before account creation; `/api/auth/verify` enforces this.
- All queries (messages, ledger, receipts, cache, approvals, refunds) are scoped by account id; tests cover receipt and cache isolation.

**Live status (2026-12-19):** server-side verification, account isolation, hosted live chat, cache, and receipt signing/verification are tested (see [`docs/evidence/hosted/`](docs/evidence/hosted/)). Real browser Google sign-in still requires a `GOOGLE_CLIENT_ID` whose authorized JavaScript origin includes `https://struk-production.up.railway.app`; without it the UI shows a configuration note and refuses sign-in. There is no login bypass in app code.

## Compliance summary

All 10 product-hygiene items are addressed; two are honestly N/A:

1. Unsupported claims removed/dated; 2. third-party inventory in [`THIRD_PARTY.md`](THIRD_PARTY.md); 3. first-login consent + age check; 4. cookie banner + policy (single strictly-necessary session cookie, no tracking); 5. Terms at `/legal/terms`; 6. **N/A** — no emails sent; 7. account/data deletion (`DELETE /api/account`, UI button, test); 8. age 13+ confirmation stored; 9. Cookie Policy at `/legal/cookies`; 10. **N/A** — no reviews/testimonials feature.

This is product hygiene, not legal advice. Details: [`internal/compliance.md`](internal/compliance.md).

## Building-block findings and upstream contribution

- **Issue #1227 + PR #1228 on `openminion/openminion`:** OpenMinion's freshness verifier rejected dated evidence inside JSON-string tool payloads (`_contains_dated_evidence` only walked dict/list/tuple). We hit it live, worked around it by returning dicts with top-level `observed_at`, and submitted a tested fix. Evidence: [`docs/evidence/upstream/`](docs/evidence/upstream/).
- Also reproduced: profile display-name vs `agent_id` resolution mismatch; fixed ~11k-token prompt overhead / tool-surface blow-up (89,821 input tokens with default tools vs 4,628 with `tools=[]` for hello); leaked tool-call prose shown as an answer without a guard.
- Full inventory and severity language: [`BUILDING_BLOCKS_TESTED.md`](BUILDING_BLOCKS_TESTED.md), [`WHAT_WE_LEARNED.md`](WHAT_WE_LEARNED.md), [`THREAT_MODEL.md`](THREAT_MODEL.md).

## Tests and evidence

```bash
.venv/bin/python -m pytest -q                         # 44 offline tests, no network/API key
# Live full flow (needs GEMINI_API_KEY, SESSION_SECRET, fresh dirs):
export GEMINI_API_KEY=... SESSION_SECRET=... STRUK_KEYS_DIR="$PWD/data/keys"
export STRUK_DATA_DIR=/tmp/struk-live OPENMINION_HOME=/tmp/struk-live/openminion OPENMINION_DATA_ROOT=/tmp/struk-live/openminion
rm -rf /tmp/struk-live
.venv/bin/python scripts/smoke_day2_live.py --out /tmp/struk-live/evidence
```

- Offline tests cover auth/session, account isolation, API contract, cache persistence, approval gate/idempotency, triage schema/fallback, tools, grounding including ISO timestamps, JCS/Merkle/signing, tamper detection, CLI verify exit codes, legal/font routes.
- Live evidence and run1 failure: [`docs/evidence/day2/`](docs/evidence/day2/). Hosted Railway run evidence: [`docs/evidence/hosted/`](docs/evidence/hosted/). Upstream patch/issue/PR evidence: [`docs/evidence/upstream/`](docs/evidence/upstream/).
- OpenSSL signature cross-check: [`docs/evidence/day2/openssl_crosscheck.txt`](docs/evidence/day2/openssl_crosscheck.txt) (`scripts/openssl_crosscheck.py`); independent ML-DSA-65 verification with PQClean: [`docs/evidence/day2/mldsa_pqclean_crosscheck.txt`](docs/evidence/day2/mldsa_pqclean_crosscheck.txt) (`scripts/mldsa_crosscheck.py`, optional `pq` extra).
- Demo video: [`docs/demo/struk_demo.mp4`](docs/demo/struk_demo.mp4) + [`docs/demo/README.md`](docs/demo/README.md) (`scripts/record_demo.js`, `scripts/make_demo_video.py`).
- UI browser smoke (Playwright, Chromium; on this box Chromium needs libs from Playwright's Firefox dir via `STRUK_UI_LD_LIBRARY_PATH`, or use `STRUK_UI_BROWSER=firefox`): [`scripts/ui_smoke_live.js`](scripts/ui_smoke_live.js), output/screenshots in [`docs/evidence/day2/ui/`](docs/evidence/day2/ui/).
- Clean-clone reproducibility steps and measured log: [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md).

## Honest limitations

- The hosted demo uses the bundled **retail fixture ledger**; no real orders, payments, or money movement exist. The data path is pluggable: set `STRUK_FIXTURES_DIR` to a directory with the same `retail_orders.json` / `return_policy.json` shape and the tool evidence source changes to `local_fixture` (covered by a test).
- Costs are list-price **estimates** marked `est.`: the known demo model (`gemini-3.1-flash-lite-preview`) defaults to `$0.25`/1M input and `$1.50`/1M output, and `STRUK_INPUT_USD_PER_MTOK`/`STRUK_OUTPUT_USD_PER_MTOK` override the table. They are not provider billing data; unknown models stay unpriced.
- Gemini can rate-limit (HTTP 429) after rapid calls; the smoke retries only retryable held responses and records attempts.
- Grounding is deterministic claim extraction over tool evidence, not a proof of truth; receipts prove what the runtime recorded and signed, not that external data is correct.
- Private keys for the hosted deployment are generated on first boot on a mounted volume (0600, outside git); production key custody/KMS and automatic rotation are out of scope. ML-DSA-65 signing uses OpenSSL (independent PQClean verification is in `scripts/mldsa_crosscheck.py`).
- Cortensor live endpoint results are point-in-time; the bundled fallback is clearly labelled with its capture time.
- No Quest/on-chain anchoring, no PQ transport, no “quantum-safe AI” claim.

## Repository map

| Path | Contents |
|---|---|
| `app/` | FastAPI routes, Google token verification/session auth, SQLite store |
| `struk/` | runtime, routing, tools, grounding, approvals, receipts, JCS, signing, verify, CLI |
| `tenants/fixtures/` | demo retail orders/return policy + Cortensor fallback snapshot |
| `web/` | ledger UI, legal pages, favicon, bundled fonts |
| `keys.json` | public receipt signing manifest |
| `config/openminion/agents.json` | OpenMinion profiles/providers (no secrets) |
| `tests/` | 44 offline tests |
| `scripts/` | live API smoke + Playwright UI smoke |
| `docs/evidence/` | raw recorded live/UI/upstream evidence |
| `docs/demo/` | recorded demo MP4, poster, captions, run log, disclosures |
| `docs/REPRODUCIBILITY.md` | clean-clone verification log |
| `internal/` | working truth register, decisions, architecture, checklist, handoff |
| `BUILDING_BLOCKS_TESTED.md`, `WHAT_WE_LEARNED.md`, `THREAT_MODEL.md`, `THIRD_PARTY.md` | hackathon-required analysis docs |

## Credits and license

- Built for **Cortensor Hackathon #5** by **Solution** ([github.com/solutiono1](https://github.com/solutiono1), `solutionkanu206128@gmail.com`). No AI co-authors.
- Ledger UI adapted from our earlier BTL Runtime Hackathon build (`solutiono1/receipts`, July 2026); backend, tools, receipts, and verification rebuilt in Python on OpenMinion.
- OpenMinion 0.1.26 (Apache-2.0). This project is Apache-2.0 — see [`LICENSE`](LICENSE). Third-party components listed in [`THIRD_PARTY.md`](THIRD_PARTY.md).
