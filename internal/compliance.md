# Compliance & professionalism checklist (10 items)

Product hygiene, **not legal advice**. Status as of 2026-12-17 (Day 4 final audit complete; see checklist below).

| # | Item | Applies | Implementation | Status |
|---|---|---|---|---|
| 1 | Remove unsupported claims | Yes | Copy states demo fixtures, unpriced costs, dated Cortensor stats, PQC = receipt signatures only (no "quantum-safe AI"/PQ transport/chain claims), no invented metrics/testimonials. | [x] audited in README/BUILDING_BLOCKS_TESTED/WHAT_WE_LEARNED/THREAT_MODEL + video disclosure (TTS, operator cookie, fixtures, unpriced costs) |
| 2 | Audit third-party SDKs | Yes | `internal/THIRD_PARTY.md` lists Python deps + bundled IBM Plex fonts + Google Identity Services script (only external browser script); no analytics/ad pixels. | [x] `THIRD_PARTY.md` complete with versions/licenses + browser assets |
| 3 | Check form consent | Yes | First sign-in consent modal requires two unchecked boxes (Terms/Privacy agreement + age 13+); stored `consent_at`/`age_confirmed_at`; `/api/auth/verify` rejects new accounts without both. Chat scope notice says demo fixtures, don't paste sensitive data. | [x] implemented; UI smoke checks both-boxes enforcement + cancel |
| 4 | Add cookie consent banner | Yes | First visit shows banner: single strictly-necessary HttpOnly session cookie, no tracking; links Cookie Policy; dismissal in `localStorage.struk_cookie_notice`; no non-essential cookie exists. | [x] implemented; UI smoke checks first visit/dismiss/persist |
| 5 | Create TOS | Yes | `web/legal/terms.html` at `/legal/terms`: demo scope, accounts, acceptable use, AI/human approval, receipts, no warranty, changes, contact; linked in sign-in gate, modal, footer. | [x] implemented; API/UI tests check route + links |
| 6 | Add unsubscribe link in emails | No | App sends no email/marketing; documented N/A in Privacy §3. | [x] N/A documented |
| 7 | Handle data deletion requests | Yes | UI "delete account & data" + `DELETE /api/account` removes account, sessions, messages, ledger, cache, receipts, approvals, refunds; clears cookie. Test asserts rows removed. | [x] implemented + tested |
| 8 | Require age consent for kids' data | Yes | Not directed to under-13s; consent modal requires "I am 13 years of age or older"; stored `age_confirmed_at`; Privacy §7 + Terms explain. | [x] implemented + UI smoke |
| 9 | Create cookie policy | Yes | `web/legal/cookies.html` at `/legal/cookies`: cookie name/purpose/lifetime/HttpOnly/SameSite, three localStorage keys, no third-party/ad cookies, how to clear. | [x] implemented; updated to three storage keys + self-hosted fonts |
| 10 | Remove fake reviews | No | No reviews/testimonials/user counts exist; ledger/usage numbers are measured per account or labelled demo fixture. | [x] N/A documented |

## Privacy page contents (`web/legal/privacy.html`)
- Data stored: Google profile basics, consent/age timestamps, messages/replies, ledger/token/model/receipt/approval rows, session cookie.
- Where: local SQLite on demo host; OpenMinion state dirs 0700 / DBs 0600.
- Why: provide agent, show ledger/receipts, gate actions.
- Third parties: Google sign-in; model provider receives prompt/tool context; Cortensor tenant reads public endpoints with no personal data; no analytics/ads.
- Retention/deletion: delete-account removes linked rows; Privacy wording aligned to hard delete.
- Children: 13+ confirmation.
- Not legal advice note / last updated 2026-12-17.

## Final audit checklist (Day 4)
- [x] README/docs/video copy audit for item 1 (unsupported claims removed/dated; video TTS + operator-cookie + fixture disclosures in `docs/demo/README.md`).
- [x] `THIRD_PARTY.md` complete with versions + licenses.
- [x] Legal/UI copy matches actual behavior: 13+ in modal/Privacy/Terms, deletion hard-deletes account + linked rows, Cookie Policy lists three localStorage keys, fonts self-hosted under `web/fonts/` with OFL license.
- [x] No secrets/private keys in staged tree (real key value scan + path scan clean); commits authored/committed only by `Solution <solutionkanu206128@gmail.com>`; no AI trailers.
