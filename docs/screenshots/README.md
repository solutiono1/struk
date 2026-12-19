# Screenshots

Every screenshot shows the **hosted** Struk site at
https://struk-production.up.railway.app, captured on 2026-12-19 with Playwright.
`raw/` holds the untouched captures:

- Desktop: `scripts/capture_screenshots.js` (1440x900 at 2x)
- Mobile: `scripts/capture_mobile_screenshots.js` (390x844 at 2x)

The signed-in shots use an operator-minted signed session cookie for hosted
smoke accounts (there is no login bypass in app code). The signed-out shots use
no cookie.

## Backdrop versions (what the README shows)

`backdrop/` holds presentation versions composited by the author onto a painted
backdrop, with the same basenames copied to `docs/screenshots/` for the README:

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
| `cookie-banner.png` | First-visit cookie banner over the sign-in gate |

## Raw captures (plain UI)

| File | Shows |
| --- | --- |
| `raw/11_mobile.png` | Mobile (390x844) after the layout rework: compact header + MENU, grounded order 2201 answer, two-line evidence chip, swipeable prompts, ledger below |
| `raw/12_mobile_menu.png` | Mobile MENU sheet (sound, account, sign out, delete account) |
| `raw/13_mobile_receipt.png` | Mobile receipt drawer, verified with both signatures |
| `raw/14_mobile_receipt_mid.png` | Mobile receipt drawer scrolled to the stacked Turn / Request sections |
| `raw/15_mobile_full.png` | Mobile full-page capture after the answer |
| `raw/01`..`10` | Desktop state-by-state captures behind the backdrop versions |
