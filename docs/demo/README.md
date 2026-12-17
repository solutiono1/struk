# Struk demo video

**File:** [`struk_demo.mp4`](struk_demo.mp4) — 2:59, 1440×900, 25 fps, H.264 + AAC, ~7 MB.  
**Poster:** [`poster.png`](poster.png) (receipt verified — both signatures valid).  
**Captions:** burned in, plus [`subtitles.srt`](subtitles.srt).

## What is in the recording

The screen capture is a **real, unedited Playwright run** against the live FastAPI app on 2026-12-17: real OpenMinion 0.1.26 agent turns with `gemini-3.1-flash-lite-preview` through OpenMinion's `openai` provider, real tool calls, real approval hold/approve execution, real Cortensor public status fetch, and real receipt signing/verification with the local keys. Nothing on screen was mocked or re-typed after the fact.

| Time | Beat |
|---|---|
| 00:00 | Title card + narration (TTS) |
| 00:12 | Retail desk: "Where is order 1042?" → triage → OpenMinion agent → `lookup_order` → grounded answer with evidence chip |
| 00:40 | Receipt drawer: Merkle root recomputed, Ed25519 + ML-DSA-65 signatures both verify |
| 00:47 | "Tamper + verify" flips one field → root mismatch + both signatures fail |
| 00:58 | Refund request → `APPROVAL_REQUIRED`; exact invocation held, no refund issued |
| 01:20 | Human clicks **Approve & run** → stored invocation executes once; signed action receipt verifies |
| 01:36 | Normalized repeat question → **CACHE HIT** (0 model calls/tokens, references original receipt) |
| 01:42 | Out-of-scope request ("Do my taxes") → held at triage, no tool called |
| 01:55 | Cortensor desk (read-only): live network status + p95 latency, grounded with observation time |
| 02:32 | "Change the gateway config" → held (read-only desk) |
| 02:39 | Return to retail ledger; end card with repo + OpenMinion issue/PR links |

## Honest disclosures

- **Narration is synthesized TTS**, not a human voice. `scripts/make_demo_video.py` sends the narration segments to Google Translate's public text-to-speech endpoint and lays them over the recording; the script is committed for transparency. The screen content and replies are the recorded run.
- **Session setup:** because no live Google OAuth client was configured in the recording environment, the browser session was seeded the same way `scripts/ui_smoke_live.js` does it — operator mints a normal signed session cookie for a temp-DB account (`SESSION_SECRET`). There is no login bypass in app code; the Google sign-in gate and server-side token verification are tested separately (`tests/test_auth.py`, `tests/test_api.py`). The signed-out gate is shown in `docs/evidence/day2/ui/ui_10_signin_consent.png`.
- **Fixture retail data:** orders, policy, and refunds are demo fixtures and labelled as such in the UI and receipts.
- The first-visit cookie banner remains visible during the recording because the recorder did not dismiss it; it is the real app UI.
- Costs show `$0.0000` with the "unpriced / est." notice because no price table was configured; token counts are the measured runtime facts.

## Reproduce the recording

The raw browser recording (`.webm`, ~33 MB) and intermediate TTS audio are gitignored; the committed [`raw/walkthrough.json`](raw/walkthrough.json) and [`raw/record_console.txt`](raw/record_console.txt) are the timeline/reply log from the run, and the final MP4 is built from that recording.

```bash
# 1. Start the app on a fresh temp state with real keys (see repo README)
# 2. Record the live walkthrough with Playwright:
NODE_PATH=/home/solution/ciro/node_modules \
STRUK_UI_LD_LIBRARY_PATH=/home/solution/.cache/ms-playwright/firefox-1572/firefox \
STRUK_SESSION_TOKEN="$(cat /tmp/struk-ui-token.txt)" \
STRUK_BASE_URL=http://127.0.0.1:8010 \
node scripts/record_demo.js
# 3. Build title/end cards, TTS narration, burned-in captions, and MP4:
.venv/bin/python scripts/make_demo_video.py
```

The run log (`raw/walkthrough.json`) includes the mark timestamps and the exact on-screen replies/chips for each turn.
