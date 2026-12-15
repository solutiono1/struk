# Compliance & professionalism checklist (10 items)

Product hygiene, **not legal advice**. Every applicable item must be implemented + linked before submission. Status updated as built.

| # | Item | Applies | Implementation plan | Status |
|---|---|---|---|---|
| 1 | Remove unsupported claims | Yes | Copy audit of UI + README + docs + video script: no "quantum-safe AI", no invented percentages/testimonials, prices labelled exact vs `est.`, Cortensor stats dated + sourced, claims link to tests/measurements. | [ ] Day 1 copy pass, Day 4 final audit |
| 2 | Audit third-party SDKs | Yes | `docs/THIRD_PARTY.md`: name, version, license, purpose; pin deps in `pyproject.toml`; only external script loaded is Google Identity Services (`accounts.google.com/gsi/client`); no analytics/ad pixels; no unknown SDKs. | [ ] Day 1 list, Day 4 final |
| 3 | Check form consent | Yes | Sign-in = only auth form; first login shows consent step (what we store: email/name, messages, receipts; why; deletion path; links to Terms/Privacy/Cookie). No pre-ticked boxes. Chat notice: demo fixtures, don't paste sensitive personal data. | [ ] Day 2 |
| 4 | Add cookie consent banner | Yes | Single strictly-necessary httpOnly session cookie; no tracking/ads; small banner explains this + links Cookie Policy; dismissal stored in localStorage; no non-essential cookie loaded before consent. | [ ] Day 2 |
| 5 | Create TOS | Yes | `web/legal/terms.html` (plain language: demo support assistant, no warranty, acceptable use, accounts/18+, Google sign-in, liability, changes) + footer/gate link. | [ ] Day 2–3 |
| 6 | Add unsubscribe link in emails | No | App sends no email/marketing. Documented N/A in README/Policy; if email added, unsubscribe mandatory. Do not build email infra. | [x] N/A documented |
| 7 | Handle data deletion requests | Yes | UI "Delete my data" + `DELETE /api/account`: removes account row, chats/messages, ledger, cache, receipts, approvals; clears session cookie; confirmation screen. Privacy page explains. | [ ] Day 2 |
| 8 | Require age consent for kids' data | Yes | Not directed to children; consent step requires checking "I am 18 or older"; Terms state no under-18 accounts and no knowing collection of children's data; stored `age_confirmed_at`. | [ ] Day 2 |
| 9 | Create cookie policy | Yes | `web/legal/cookies.html`: cookie name, purpose (session), lifetime, httpOnly/sameSite, no third-party/ad cookies, how to clear. | [ ] Day 2–3 |
| 10 | Remove fake reviews | No | No reviews/testimonials/user counts exist; none will be invented. Metrics shown are measured from current account/run or labelled demo fixtures. | [x] N/A documented |

## Privacy page contents (web/legal/privacy.html)
- Data stored: Google account basics (email, name, picture, subject id), chat messages, ledger entries, receipts (pseudonymous account ref), approval records, cache entries.
- Where: local SQLite on the server running the demo; OpenMinion local state dir permissioned 0700/0600.
- Why: provide the agent, show receipts/ledger, verify actions.
- Third parties: Google sign-in; configured model provider receives prompt/tool context to answer; no analytics/ads.
- Retention/deletion: delete account removes linked rows; demo data may be reset; contact path.
- Not legal advice note / last updated date.
