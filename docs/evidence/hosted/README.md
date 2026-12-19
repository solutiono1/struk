# Hosted evidence (2026-12-19)

Target: **https://struk-production.up.railway.app** (Railway, Docker image built from this repo's `Dockerfile`: Python 3.12 + OpenSSL 3.5.5, volume mounted at `/data`).

- `health_2026-12-19.json`: `/api/health` live at deploy time; OpenMinion `0.1.27`, model `gemini-3.1-flash-lite-preview`, signing configured with `ed25519-2026-12` + `ml-dsa-65-2026-12`.
- `config_2026-12-19.json`: pricing configured, two tenants.
- `chat_retail_order_1042.json`: live `POST /api/chat` (retail). `ROUTED`, grounded answer, 13,315 in / 392 out tokens, cost estimate `$0.00391675` (`costIsEstimate: true`), receipt `rcpt_f8d5b86480664a919168cdfb9e3213a2`.
- `chat_cortensor_status.json`: live Cortensor tenant, source `live`, 12,901 in / 819 out tokens, receipt recorded.
- `chat_retail_cache_hit.json`: normalized repeat of the order question returned `CACHE_HIT`, 0 tokens, `$0` cost.
- `receipt_verify_2026-12-19.json`: hosted receipt re-verified with both Ed25519 and ML-DSA-65, Merkle root matched.
- `keys_2026-12-19.json`: hosted public manifest served at `/keys.json` (keys generated on the `/data` volume at first boot).

The hosted smoke session was seeded with an operator-minted signed session cookie (same mechanism as the local demo; no app login bypass), because the Google OAuth client id was not yet configured at deploy time.
