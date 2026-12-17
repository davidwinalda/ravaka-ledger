#!/usr/bin/env python3
"""Synthesize the narration lines with the neural voice en-US-BrianNeural.

Each line is synthesized with edge-tts, its leading/trailing silence is trimmed,
it is fitted into its scene slot (speaking rate is nudged automatically, then a
tiny atempo as a last resort), loudness-matched, and written to
assets/audio/voice/. A timings.json records every start/end so the music bed can
duck under the voice and index.html can place the clips.

Usage: python3 scripts/build_voice.py [--dry]
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets/audio/voice"
CACHE_DIR = ROOT / ".media/audio/voice-cache"
HELPER = Path(__file__).resolve().parent / "tts_synth.py"
VOICE = "en-US-BrianNeural"
BASE_RATE = -10      # relaxed edge-tts rate (%) — no faster than natural pace
MAX_RATE = 0         # never push the speaker faster than natural pace
TARGET_LUFS = -16.0  # per-clip loudness, so the mix is consistent
SR = 48000
# Silence trimming: speech = anything over -42 dBFS; keep a breath of padding.
SILENCE_DB = -42.0
PAD_HEAD = 0.04
PAD_TAIL = 0.10

# (id, start, max_end, text) — slots leave the scene boundary and SFX clear.
LINES = [
    ("01-hook", 0.36, 7.62,
     "An AI worker read a hundred thousand rows. Later, it only keeps a summary. "
     "The one row that matters? Gone."),
    ("02-reveal", 8.10, 17.34,
     "This is Ravaka Ledger. Every step is written down, verbatim. Nothing summarised. "
     "Nothing thrown away. Before every answer, it re-reads it all."),
    ("03a-same-ai", 17.64, 22.78,
     "Same AI. Same nine questions. Same grading. Only memory changes."),
    ("03b-search-first", 22.80, 25.74,
     "Search first: eight chunks, three out of nine."),
    ("03c-last-minutes", 25.80, 28.70,
     "Last few minutes: five and a half out of nine."),
    ("03d-whole-notebook", 28.80, 32.22,
     "The whole notebook: nine out of nine."),
    ("04a-prove", 32.58, 34.80,
     "It also has to prove its answers."),
    ("04b-receipt", 34.86, 38.64,
     "Every claim points to a receipt: an exact event and line."),
    ("04c-click", 38.70, 40.92,
     "Click it: the line lights up."),
    ("04d-rejected", 41.10, 44.40,
     "No matching line? The claim is rejected."),
    ("05a-real-session", 45.78, 50.94,
     "This is a real session on SubQ Savant: thirty-three steps, a hundred thousand rows."),
    ("05b-one-request", 51.00, 56.26,
     "One request carries one point nine million tokens — almost half the four million window."),
    ("06a1-change", 56.58, 58.74,
     "Change one value in a copy."),
    ("06a2-becomes", 58.78, 60.78,
     "Thirty-seven becomes ninety-nine."),
    ("06b-caught", 60.84, 62.90,
     "The ledger catches it at event six."),
    ("06c-edited", 62.94, 66.90,
     "This record was edited after it was written."),
    ("07-cost", 67.38, 74.22,
     "Reading everything sounds expensive? It reads in full once — then eighty-six percent comes from cache."),
    ("08-end", 74.64, 79.02,
     "One notebook. Every step. Every answer, with proof."),
]


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def synth_mp3(text, rate, dest):
    """Synthesize text at rate% to dest (mp3) via edge-tts, cached with sentence timings."""
    key = hashlib.sha1(f"{VOICE}|{rate}|{text}".encode()).hexdigest()[:12]
    cached = CACHE_DIR / f"{key}.mp3"
    bounds_path = CACHE_DIR / f"{key}.bounds.json"
    if not cached.exists() or not bounds_path.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        job = {"text": text, "voice": VOICE, "rate": rate, "media": str(cached)}
        out = subprocess.run(
            ["uvx", "--from", "edge-tts", "python", str(HELPER)],
            input=json.dumps(job), capture_output=True, text=True, check=True).stdout
        bounds_path.write_text(out.strip() or "[]")
    dest.write_bytes(cached.read_bytes())
    return json.loads(bounds_path.read_text())


def decode_pcm(path):
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(SR), "-ac", "2", "-f", "f32le", "-"])
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)


def speech_bounds(x):
    """Trim leading/trailing silence: return (start_s, end_s)."""
    thr = 10 ** (SILENCE_DB / 20.0)
    idx = np.flatnonzero(np.max(np.abs(x), axis=1) > thr)
    total = len(x) / SR
    if idx.size == 0:
        return 0.0, total
    return max(0.0, idx[0] / SR - PAD_HEAD), min(total, idx[-1] / SR + PAD_TAIL)


def integrated_lufs(path):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
                        "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr)
    return float(m[-1]) if m else -23.0


def fit(text, start, max_end, workdir, ident):
    slot = max_end - start
    rate = BASE_RATE
    atempo = 1.0
    mp3 = workdir / f"{ident}.mp3"
    bounds = []
    for _ in range(5):
        bounds = synth_mp3(text, rate, mp3)
        x = decode_pcm(mp3)
        t0, t1 = speech_bounds(x)
        d = t1 - t0
        if d <= slot:
            break
        # edge-tts rate is roughly linear in tempo: scale from the current rate.
        needed = (rate + 100.0) * d / slot - 100.0
        new_rate = min(MAX_RATE, max(rate + 1, int(round(needed))))
        if new_rate == rate:
            break
        rate = new_rate
    # Last resort: a small atempo if the cap was reached and speech still overruns.
    if d > slot:
        atempo = min(1.12, d / slot)
        d = d / atempo

    # Decode, trim silence, optional atempo, then loudness-match to TARGET_LUFS.
    pre = workdir / f"{ident}.pre.wav"
    af = f"atrim=start={t0:.4f}:end={t1:.4f},asetpts=PTS-STARTPTS"
    if atempo > 1.0001:
        af += f",atempo={atempo:.4f}"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-af", af,
         "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(pre)])
    lufs = integrated_lufs(pre)
    gain = TARGET_LUFS - lufs
    final = OUT_DIR / f"{ident}.wav"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(pre), "-af", f"volume={gain:.2f}dB",
         "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(final)])
    d_final = len(decode_pcm(final)) / SR
    sentences = []
    for b in bounds:
        if b["type"] != "SentenceBoundary":
            continue
        s0 = max(0.0, (b["offset"] - t0) / atempo)
        s1 = min(d_final, (b["offset"] + b["duration"] - t0) / atempo)
        if s1 > s0:
            sentences.append({"start": round(s0, 3), "end": round(s1, 3), "text": b["text"]})
    if not sentences:
        sentences = [{"start": 0.0, "end": round(d_final, 3), "text": text}]
    return {
        "id": ident,
        "file": f"assets/audio/voice/{ident}.wav",
        "text": text,
        "start": round(start, 2),
        "end": round(start + d_final, 2),
        "slotEnd": round(max_end, 2),
        "mediaDuration": round(d_final, 3),
        "ratePercent": rate,
        "atempo": round(atempo, 3),
        "lufs": round(integrated_lufs(final), 1),
        "sentences": sentences,
    }


def main():
    dry = "--dry" in sys.argv
    workdir = CACHE_DIR / "_work"
    workdir.mkdir(parents=True, exist_ok=True)
    if not dry:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for ident, start, max_end, text in LINES:
        slot = max_end - start
        if dry:
            mp3 = workdir / f"{ident}.mp3"
            synth_mp3(text, BASE_RATE, mp3)
            t0, t1 = speech_bounds(decode_pcm(mp3))
            d = t1 - t0
            need = max(0, round((BASE_RATE + 100) * d / slot - 100))
            print(f"{ident:20} speech@+{BASE_RATE}% {d:5.2f}s / slot {slot:4.2f}s "
                  f"(need rate {need:+d}%)")
            continue
        r = fit(text, start, max_end, workdir, ident)
        rows.append(r)
        over = r["end"] - r["slotEnd"]
        flag = "  OVER!" if over > 0.01 else ""
        print(f"{ident:20} {r['start']:5.2f}–{r['end']:5.2f}  rate {r['ratePercent']:+3d}%  "
              f"atempo {r['atempo']:.3f}  {r['lufs']:5.1f} LUFS{flag}")
    if not dry:
        (OUT_DIR / "timings.json").write_text(json.dumps(rows, indent=2) + "\n")
        print(f"wrote {OUT_DIR / 'timings.json'} ({len(rows)} clips)")


if __name__ == "__main__":
    main()
