# Third-Party Components

Audit date: 2026-12-17. Versions are those installed in the development venv (`.venv`) used for the recorded tests/runs. Direct dependencies are declared in `pyproject.toml`; transitive versions come from `importlib.metadata` in that venv.

## Runtime / direct dependencies

| Component | Version | License | Purpose |
|---|---|---|---|
| OpenMinion (`openminion`) | 0.1.26 | Apache-2.0 | Python agent runtime, tool decorators, approval policy, stats, freshness verification |
| FastAPI | 0.168.1 | MIT | HTTP API framework |
| Uvicorn | 0.57.0 | BSD-3-Clause | ASGI server |
| Pydantic | 2.14.4 | MIT | Triage schema and settings validation |
| HTTPX | 0.29.0 | BSD-3-Clause | Triage call to Gemini-compatible endpoint; Cortensor public endpoint fetches |
| python-dotenv | 1.2.4 | BSD-3-Clause | `.env` loading for local runs |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | Ed25519 signing/verification, Google JWKS RS256 verification |
| SQLite (Python stdlib `sqlite3`) | Python 3.12 stdlib | PSF-2.0 | Local app database |
| OpenSSL CLI | system 3.5.x | Apache-2.0 | ML-DSA-65 keygen/sign/verify for receipt seal (not bundled in repo) |

## Development dependencies

| Component | Version | License | Purpose |
|---|---|---|---|
| pytest | 9.2.0 | MIT | Offline test suite |
| Playwright (`playwright` npm module in `/home/solution/ciro/node_modules`, not a project runtime dependency) | supplied by host | Apache-2.0 | Local browser UI smoke only; not loaded by the app or required to run Struk |

Optional extra `pq` installs **`pqcrypto` 1.0.0** (PQClean/liboqs bindings) for the independent ML-DSA-65 verification cross-check (`scripts/mldsa_crosscheck.py`); it is not required at runtime. `dilithium-py` is not used. `google-auth` is also **not installed**; Google ID token verification is implemented directly with `cryptography` and Google's JWKS endpoint.

## Notable transitive Python packages (installed via OpenMinion/FastAPI)

| Component | Version | License |
|---|---|---|
| Starlette | 1.10.0 | BSD-3-Clause |
| python-multipart | not installed | — |
| SQLAlchemy | 2.1.10 | MIT |
| Alembic | 1.18.4 | MIT |
| aiosqlite | 0.22.1 | MIT |
| anyio | 4.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| h11 | 0.16.0 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| idna | 3.22 | BSD-3-Clause |
| pydantic_core | 2.50.5 | MIT |
| annotated-types | 0.8.0 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| jsonschema | 4.26.0 | MIT |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| PyYAML | 6.0.5 | MIT |
| rich | 15.0.0 | MIT |
| prompt_toolkit | 3.0.53 | BSD-3-Clause |
| typer | 0.29.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| shellingham | 1.5.4 | ISC |
| psutil | 7.2.2 | BSD-3-Clause |
| Pillow | 12.3.0 | MIT-CMU |
| Send2Trash | 2.2.0 | BSD-3-Clause |
| platformdirs | 4.15.1 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| cffi | 2.1.1 | MIT-0 |
| pycparser | 3.12 | BSD-3-Clause |
| graphfakos | 0.0.14 | Apache-2.0 |
| sophiagraph | 0.0.12 | Apache-2.0 |
| opentelemetry-api | 1.46.1 | Apache-2.0 |
| Mako | 1.4.3 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| markdown-it-py | 4.3.0 | MIT |
| mdurl | 0.1.2 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| attrs | 26.1.0 | MIT |
| iniconfig | 2.3.1 | MIT |
| pluggy | 1.7.0 | MIT |
| wcwidth | 0.9.6 | MIT |
| tzdata | 2026.6 | Apache-2.0 |

## Browser-loaded assets and third parties

| Asset / service | Source | License / terms | Notes |
|---|---|---|---|
| IBM Plex Mono 400/500/600 + IBM Plex Sans variable (WOFF2) | Bundled from Google Fonts CSS / IBM Plex | SIL Open Font License 1.1 (`web/fonts/OFL.txt`) | Served locally from `/fonts/{name}`; **no external font request at runtime** |
| Google Identity Services (`https://accounts.google.com/gsi/client`) | Loaded by `web/index.html` only when `GOOGLE_CLIENT_ID` is configured | Google API terms | The **only** third-party browser script; used solely for sign-in. No analytics, ads, pixels, tag managers, or CDNs |
| Google JWKS (`https://www.googleapis.com/oauth2/v3/certs` / configured certs URL) | Fetched server-side by `app/auth.py` during token verification | — | Not loaded in browser; cached in-process |
| Gemini API via OpenMinion `openai` provider (`https://generativelanguage.googleapis.com/v1beta/openai`) | Server-side model calls | Google API terms | Receives prompts/tool context needed to answer |
| Cortensor public API (`https://api.cortensor.app/health`, `/public/stats/summary`) | Server-side GETs by Cortensor tenant tools | Public endpoints | No personal data sent; fallback to bundled snapshot |

## Repository-authored vs reused

- **Reused:** ledger UI design and CSS/JS base adapted from the author's own earlier BTL Runtime build `solutiono1/receipts` (no third-party UI frameworks; vanilla HTML/CSS/JS).
- **Repo-authored:** FastAPI backend, OpenMinion runtime integration, tenant tools/fixtures, triage, grounding, approval store, receipt v1, JCS, Merkle, hybrid signing, verifier/CLI, legal pages.
- **Not used:** Node/Express, Tailwind/React, analytics SDKs, Sentry, Stripe, BTL gateway.

## Notes

- `LICENSE` at repo root is Apache-2.0 for Struk. Third-party components remain under their own licenses.
- No AI co-authors or additional contributors are listed in git history.
