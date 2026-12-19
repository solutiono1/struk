# Reproducibility check

**Run date:** 2026-12-17  
**Source:** public GitHub clone `https://github.com/solutiono1/struk.git`, branch `phase-2-day2-tools` at commit `0c67030` (the branch that becomes the Day 2/3/4 PR).  
**Host:** Linux, OpenSSL 3.5.5 (27 Jan 2026), Python 3.12.16 via `uv`.

## What was run in a fresh clone

```bash
git clone https://github.com/solutiono1/struk.git /tmp/opencode/struk-clean
cd /tmp/opencode/struk-clean
git checkout phase-2-day2-tools          # 0c67030
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest
.venv/bin/python -m struk.cli verify docs/evidence/day2/receipt_retail_order.json --manifest keys.json
.venv/bin/python scripts/openssl_crosscheck.py docs/evidence/day2/receipt_retail_order.json --manifest keys.json
```

## Results

| Check | Result |
|---|---|
| Fresh dependency install | OK; resolved `openminion 0.1.27`, `fastapi 0.168.1`, `uvicorn 0.58.0` from PyPI (`pyproject.toml` allows `openminion>=0.1.26,<0.2`) |
| Offline test suite | **41 passed, 1 warning in 13.26s (clean-clone snapshot at commit `0c67030`; the 2026-12-19 tree has 44 tests)** (warning is Starlette's `TestClient`/`httpx` deprecation notice; exit 0) |
| `struk verify` CLI | exit 0 — `ok: true`, `computed_merkle_root_sha256 == merkle_root_sha256` (`64d6d889…86ee`, 20 leaves), Ed25519 verified, ML-DSA-65 verified |
| OpenSSL stock-CLI cross-check | exit 0 — original: both signatures `Signature Verified Successfully`; tampered `status→ESCALATED`: root mismatch, both signatures fail |
| App import + routes (TestClient, temp state) | `/api/health` 200, `/api/config` 200, `/api/usage` 401 unauthenticated, `/legal/privacy` 200, `/fonts/ibm-plex-mono-400.woff2` 200, `/keys.json` 200 |

Raw command outputs from the clean clone are reproduced below (trimmed to the relevant lines):

```text
$ git checkout phase-2-day2-tools && git log --oneline -1
0c67030 feat: Day 4 — verify CLI, public docs, upstream fix evidence, live demo video, audit

$ uv pip install --python .venv/bin/python -e ".[dev]"
 + uvicorn==0.58.0
openminion 0.1.27 | fastapi 0.168.1

$ .venv/bin/python -m pytest
41 passed, 1 warning in 13.26s (clean-clone snapshot at commit `0c67030`; the 2026-12-19 tree has 44 tests)

$ .venv/bin/python -m struk.cli verify docs/evidence/day2/receipt_retail_order.json --manifest keys.json
{
  "computed_merkle_root_sha256": "64d6d8893ea84e369c85c43b73e8bb2d77498112e919b81a51edbd88928386ee",
  "manifest_version": 1,
  "merkle_leaf_count": 20,
  "merkle_root_sha256": "64d6d8893ea84e369c85c43b73e8bb2d77498112e919b81a51edbd88928386ee",
  "ok": true,
  "reasons": [],
  "signatures": [
    {"alg": "Ed25519", "detail": "verified", "key_id": "ed25519-2026-12", "ok": true},
    {"alg": "ML-DSA-65", "detail": "verified", "key_id": "ml-dsa-65-2026-12", "ok": true}
  ]
}

$ .venv/bin/python scripts/openssl_crosscheck.py docs/evidence/day2/receipt_retail_order.json --manifest keys.json
[original] Ed25519 (recomputed root): VERIFIED (openssl exit 0) Signature Verified Successfully
[original] ML-DSA-65 (recomputed root): VERIFIED (openssl exit 0) Signature Verified Successfully
[tampered-status] Ed25519 (recomputed root): FAILED (openssl exit 1) Signature Verification Failure
[tampered-status] ML-DSA-65 (recomputed root): FAILED (openssl exit 1) Signature Verification Failure
{"original_verified": true, "tampered_rejected": true, "ok": true}
```

## Version notes and limits

- The recorded live/UI runs and evidence under `docs/evidence/` were produced with **OpenMinion 0.1.26** (editable checkout) and `gemini-3.1-flash-lite-preview`. This clean clone resolved **OpenMinion 0.1.27** from PyPI and the 41 offline tests still passed at that commit (46 after the 2026-12-19 hosted-deploy and refund-idempotency regression tests). For an exact-version reproduction of the recorded runs, install `openminion==0.1.26` explicitly.
- This clean clone did **not** repeat the live Gemini smoke or the Playwright recording: that needs a `GEMINI_API_KEY` (not committed) and, for the real OAuth flow, a `GOOGLE_CLIENT_ID` with an authorized origin. The recorded live evidence is in `docs/evidence/day2/`, and the live smoke commands are in the README.
- Private signing keys are not in the repository. To sign fresh receipts in a clone, generate new keys with `.venv/bin/python -m struk.signing --init` (this writes a new public `keys.json` and private files under gitignored `data/keys/`); existing receipts under `docs/evidence/day2/` verify against the committed `keys.json`.
- Gemini could rate-limit; the recorded passing run is single-attempt on all routes and the retained failed run (`live_day2_summary_run1.json`) documents the freshness-verifier issue that led to upstream issue #1227 / PR #1228.
- `openssl_crosscheck.py` verifies raw signature bytes with stock `openssl pkeyutl` commands outside `struk.verify`; `mldsa_crosscheck.py` additionally verifies the OpenSSL-produced ML-DSA-65 signature with PQClean via `pqcrypto` (optional `pq` extra). Signing remains OpenSSL-only; no independent signing backend is claimed.
