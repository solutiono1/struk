#!/usr/bin/env python3
"""Assemble the recorded Struk walkthrough into a narrated, captioned demo MP4.

Inputs: docs/demo/raw/page@*.webm + walkthrough.json (from scripts/record_demo.js).
Outputs: docs/demo/struk_demo.mp4, subtitles.srt (committed) plus gitignored
intermediates narration.wav, title.mp4, end.mp4, audio/*.mp3|wav.

The narration is synthesized with Google Translate's public TTS endpoint for
this local demo artifact (disclosed in docs/demo/README.md); the screen
recording is the real live run with no edited outcomes.
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.parse
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "docs" / "demo"
RAW = DEMO / "raw"
AUDIO_DIR = DEMO / "audio"
TITLE_SECONDS = 5.0
END_SECONDS = 14.0
VIDEO_OFFSET = 3.0  # raw recording began ~3s before walkthrough t0

SEGMENTS = [
    ("intro", None, 0.5, "Struk is an AI support agent that answers, acts, holds, and proves. Built on OpenMinion 0.1 with Gemini, every turn produces a verifiable receipt."),
    ("order", "order_ask", 0.4, "I ask where order 1042 is. Structured triage routes the turn to an OpenMinion agent, which calls lookup order. The reply is grounded against tool evidence, and the receipt records tokens and calls."),
    ("receipt", "receipt_verified", 0.2, "The receipt drawer recomputes the SHA-256 Merkle root and verifies both an Ed25519 and an ML-DSA-65 signature. Both pass. Tampering with one field breaks the Merkle root and both signatures."),
    ("refund", "refund_ask", 0.6, "Refunds are write-safe tools. OpenMinion's approval callback captures the exact invocation and holds the turn, so nothing executes yet. When I approve, the stored arguments run once and produce a signed action receipt."),
    ("cache", "cache_ask", 0.3, "The same question with different spacing hits the SQLite cache: zero tokens, zero model calls, and it points to the original receipt."),
    ("tax", "tax_answer", -1.0, "Out-of-scope requests are held at triage. No tool is called and no answer is invented."),
    ("cortensor", "cortensor_ask", 0.6, "The second desk covers the Cortensor network. It reads public health and twenty-four hour stats live, grounded by seven claim checks, and labels the observation time. If an endpoint fails, it falls back to a clearly labelled snapshot."),
    ("fix", "fix_ask", 0.2, "Write requests are held: this desk is read-only."),
    ("close", "switch_retail", 0.4, "All code, raw evidence, the threat model, and our OpenMinion issue 1227 and fix pull request 1228 are in the repository. Built by Solution for Cortensor Hackathon number five."),
]


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd)}\n{proc.stderr[-2000:]}")


def split_text(text: str, limit: int = 170) -> list[str]:
    parts: list[str] = []
    current = ""
    for sentence in text.replace("—", "-").split(". "):
        sentence = sentence.strip()
        if not sentence:
            continue
        if not sentence.endswith("."):
            sentence += "."
        if len(current) + len(sentence) + 1 <= limit:
            current = (current + " " + sentence).strip()
        else:
            if current:
                parts.append(current)
            current = sentence
    if current:
        parts.append(current)
    return parts


def tts_mp3(text: str, out: Path) -> None:
    if out.exists() and out.stat().st_size > 1000:
        return
    query = urllib.parse.urlencode(
        {"ie": "UTF-8", "q": text, "tl": "en", "client": "tw-ob"}
    )
    req = urllib.request.Request(
        "https://translate.google.com/translate_tts?" + query,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    if len(data) < 1000:
        raise RuntimeError(f"TTS response too small for: {text[:40]}")
    out.write_bytes(data)


def mp3_to_pcm(mp3: Path, wav: Path) -> bytes:
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ac", "1", "-ar", "24000", "-sample_fmt", "s16", str(wav)])
    with wave.open(str(wav), "rb") as w:
        return w.readframes(w.getnframes())


def main() -> int:
    walk = json.loads((RAW / "walkthrough.json").read_text())
    if "error" in walk:
        raise SystemExit(f"recording failed: {walk['error']}")
    marks = walk["marks"]
    raw_videos = sorted(RAW.glob("page@*.webm"))
    if not raw_videos:
        raise SystemExit("raw webm not found")
    raw_video = raw_videos[0]
    dur = float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(raw_video)],
            text=True,
        ).strip()
    )
    print(f"raw video {raw_video.name}: {dur:.2f}s")

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    pcm_by_segment: dict[str, bytes] = {}
    desired: dict[str, float] = {}
    base_shift = TITLE_SECONDS + VIDEO_OFFSET
    for name, mark_key, delta, text in SEGMENTS:
        if isinstance(mark_key, str):
            desired[name] = base_shift + marks[mark_key] + delta
        else:
            desired[name] = float(delta)
        chunks = split_text(text)
        pcm = bytearray()
        for idx, chunk in enumerate(chunks):
            mp3 = AUDIO_DIR / f"{name}_{idx}.mp3"
            wav = AUDIO_DIR / f"{name}_{idx}.wav"
            tts_mp3(chunk, mp3)
            chunk_pcm = mp3_to_pcm(mp3, wav)
            pcm.extend(chunk_pcm)
            pcm.extend(b"\x00" * int(24000 * 2 * 0.12))
        pcm_by_segment[name] = bytes(pcm)

    sample_rate = 24000
    end_seconds = END_SECONDS
    total_video = TITLE_SECONDS + dur + end_seconds
    schedule: list[tuple[str, float, float, str]] = []
    prev_end = 0.0
    for idx, (name, _, _, text) in enumerate(SEGMENTS):
        start = desired[name]
        if start < prev_end + 0.2:
            start = prev_end + 0.2
        next_desired = (
            desired[SEGMENTS[idx + 1][0]] - 0.25
            if idx + 1 < len(SEGMENTS)
            else total_video - 1.0
        )
        available = max(1.0, next_desired - start)
        raw_pcm = pcm_by_segment[name]
        raw_len = len(raw_pcm) / (sample_rate * 2)
        factor = 1.0
        if raw_len > available:
            factor = min(1.6, (raw_len / available) * 1.02)
        if factor > 1.01:
            raw_wav = AUDIO_DIR / f"{name}_raw.wav"
            fitted_wav = AUDIO_DIR / f"{name}_fit.wav"
            with wave.open(str(raw_wav), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sample_rate)
                w.writeframes(raw_pcm)
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_wav), "-filter:a", f"atempo={factor:.3f}", str(fitted_wav)])
            with wave.open(str(fitted_wav), "rb") as w:
                raw_pcm = w.readframes(w.getnframes())
        pcm_by_segment[name] = raw_pcm
        length = len(raw_pcm) / (sample_rate * 2)
        end = start + length
        schedule.append((name, start, end, text))
        prev_end = end
        print(f"narration {name}: {start:.1f}s -> {end:.1f}s (speed {factor:.2f}x)")
    needed = prev_end + 1.0
    if needed > total_video:
        extra = needed - total_video
        print(f"extending end card by {extra:.1f}s")
        end_seconds += extra
        total_video = TITLE_SECONDS + dur + end_seconds
    total_video = max(total_video, prev_end + 1.0)

    # Build one PCM track.
    total_frames = int(total_video * sample_rate)
    track = bytearray(b"\x00" * (total_frames * 2))
    for name, start, end, _ in schedule:
        pcm = pcm_by_segment[name]
        offset = int(start * sample_rate) * 2
        track[offset : offset + len(pcm)] = pcm
    narration = DEMO / "narration.wav"
    with wave.open(str(narration), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(bytes(track))

    # SRT captions.
    def ts(sec: float) -> str:
        ms = int(round(sec * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    srt_lines: list[str] = []
    for i, (name, start, end, text) in enumerate(schedule, 1):
        srt_lines += [str(i), f"{ts(start)} --> {ts(end)}", text, ""]
    srt = DEMO / "subtitles.srt"
    srt.write_text("\n".join(srt_lines))

    # Title and end cards.
    def drawtext(text: str, size: int, y: int, color: str = "0x1B1B18", font: str = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf") -> str:
        safe = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")
        return f"drawtext=fontfile={font}:text='{safe}':fontcolor={color}:fontsize={size}:x=(w-text_w)/2:y={y}"

    title_vf = ",".join(
        [
            drawtext("S T R U K", 86, 270, "0x1B1B18", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"),
            drawtext("an AI agent that answers, acts, holds, and proves", 30, 390),
            drawtext("CORTENSOR HACKATHON #5  ·  OPENMINION 0.1  ·  REAL LIVE DEMO", 20, 470, "0x6B665C"),
            drawtext("retail desk  +  Cortensor desk  +  hybrid-signed receipts", 20, 510, "0x6B665C"),
        ]
    )
    end_vf = ",".join(
        [
            drawtext("S T R U K", 66, 250, "0x1B1B18", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"),
            drawtext("answers  ·  acts  ·  holds  ·  proves", 30, 350),
            drawtext("github.com/solutiono1/struk", 26, 440, "0x1B1B18"),
            drawtext("OpenMinion issue #1227  ·  fix pull request #1228", 22, 500, "0x6B665C"),
            drawtext("built by Solution  ·  Apache-2.0  ·  ledger UI adapted from our earlier build", 18, 550, "0x6B665C"),
        ]
    )
    title = DEMO / "title.mp4"
    end = DEMO / "end.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0xF7F3EA:s=1440x900:r=25:d={TITLE_SECONDS}", "-vf", title_vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "25", str(title)])
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0xF7F3EA:s=1440x900:r=25:d={end_seconds}", "-vf", end_vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "25", str(end)])

    # Concatenate title + raw + end, burn subtitles, mux narration.
    sub_path = str(srt).replace(":", "\\:")
    filter_complex = (
        f"[0:v]fps=25,format=yuv420p,setsar=1[a];"
        f"[1:v]fps=25,scale=1440:900,setsar=1[b];"
        f"[2:v]fps=25,format=yuv420p,setsar=1[c];"
        f"[a][b][c]concat=n=3:v=1:a=0,subtitles='{sub_path}':force_style='FontName=DejaVu Sans,FontSize=8,PrimaryColour=&H00F2F7F7,OutlineColour=&H00181B1B,BackColour=&H98181B1B,BorderStyle=3,Outline=1,Shadow=0,MarginV=36,MarginL=30,MarginR=30,Alignment=2'[v]"
    )
    out = DEMO / "struk_demo.mp4"
    run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(title), "-i", str(raw_video), "-i", str(end),
            "-i", str(narration),
            "-filter_complex", filter_complex,
            "-map", "[v]", "-map", "3:a",
            "-c:v", "libx264", "-preset", "medium", "-crf", "22",
            "-pix_fmt", "yuv420p", "-r", "25",
            "-c:a", "aac", "-b:a", "128k",
            "-t", f"{total_video:.2f}",
            "-movflags", "+faststart",
            str(out),
        ]
    )
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {total_video:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
