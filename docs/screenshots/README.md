# Screenshots

All screenshots were captured from the hosted Struk site at
https://struk-production.up.railway.app on 2026-12-19 with
`scripts/capture_screenshots.js` (Playwright, 1440x900 at 2x; mobile 390x844 at 2x).

`raw/` holds the untouched captures. The top-level files are copies referenced by
the README:

| File | Shows |
| --- | --- |
| `hero.png` | Retail desk after a live `ROUTED` answer for order 1042: grounded chips, evidence, ledger row |
| `receipt.png` | Receipt drawer with both signatures verified (Ed25519 + ML-DSA-65) |
| `receipt-tampered.png` | Same receipt after Tamper + verify: root mismatch and both signatures failed |
| `approval.png` | Refund approval card with the exact stored arguments waiting for a human |
| `approval-approved.png` | After Approve & run: refund id issued, action receipt chip |
| `action-receipt.png` | Action receipt verified (Ed25519 + ML-DSA-65) |
| `cortensor.png` | Cortensor desk with a live network status answer (source: live) |
| `signin.png` | Signed-out gate with the real Google Identity Services button |
| `cookie-banner.png` | First-visit cookie banner |
| `mobile.png` | Mobile viewport with a grounded order answer |

The signed-in shots use an operator-minted signed session cookie for the hosted
smoke account (no login bypass in app code). The signed-out shots use no cookie.
