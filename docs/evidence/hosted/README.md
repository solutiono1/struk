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

## Later same day (2026-12-19)

- `health_google_configured_2026-12-19.json`: `/api/health` after setting `GOOGLE_CLIENT_ID`; `google_auth_configured: true`. The signed-out page rendered the Google Identity Services button (`scripts/capture_screenshots.js`, GIS iframe present, setup note empty).
- `usage_shots3_2026-12-19.json`: account usage after the screenshot flow (order 1042 live, refund approval, action receipt, Cortensor live, order 1187 mobile).
- `receipt_verify_action_2026-12-19.json`: the hosted action receipt `rcpt_5cd90207aedb4fb0a5ec2dee7af2b09a` verified with Ed25519 + ML-DSA-65.
- **Bug found and fixed on the shared hosted DB:** approving the same refund arguments from a second account hit `sqlite3.IntegrityError: UNIQUE constraint failed: refunds.idempotency_key`. Refund idempotency is now `UNIQUE(account_id, idempotency_key)` with an automatic table migration in `store.init_db` and two regression tests (46 offline tests total). The live hosted retry then issued `rf_69c1f4db68a44d9b957b1cb3ed5af43b` and verified the action receipt.

## Mobile layout pass (2026-12-19)

- Reworked `web/index.html` for phones (<=640px): compact brand bar, desk select + MENU sheet for sound/account/session actions, hidden verbose desk notes, chat min-width fix (`main > section{min-width:0}`), 44px touch targets, shorter mobile placeholder via `matchMedia`, swipeable quick prompts, fade at the chat scroll edge, stacked receipt drawer with sticky 2x2 action grid, stacked `.kv` rows and horizontally scrollable receipt tables.
- Hosted capture after deploy: `scripts/capture_mobile_screenshots.js` on a fresh hosted account, question "Where is order 2201?", 390x844 at 2x. `document.documentElement.scrollWidth === 390`, zero console/page errors. Raw: `docs/screenshots/raw/11_mobile.png` (+ menu/drawer/full captures 12-15).
- No API or runtime behavior changed.
