#!/usr/bin/env python3
"""Rebuild the 82.8 s "Easy Lemon" music bed with ducking under the voice.

Source: assets/audio/music/easy-lemon.mp3 ("Easy Lemon" by Kevin MacLeod,
incompetech.com, CC BY 4.0). The track is trimmed to TOTAL with a short fade-in
and a 4 s fade-out, peak-normalized, then lowered ~7.5 dB under every spoken
line (read from assets/audio/voice/timings.json) with short cosine ramps.

Usage: python3 scripts/build_bgm_bed.py
"""
import json
import subprocess
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MUSIC = ROOT / "assets/audio/music/easy-lemon.mp3"
OUT = ROOT / "assets/audio/bgm-easy-lemon-bed.wav"
TIMINGS = ROOT / "assets/audio/voice/timings.json"

SR = 48000
TOTAL = 82.8          # matches index.html (data-duration) after the 1.2x retime
N = int(round(TOTAL * SR))
FADE_IN = 0.40
FADE_OUT = 4.00
PEAK = 0.97
DUCK_GAIN = 0.42     # ~-7.5 dB under the voice
ATTACK = 0.22        # seconds to duck before a line starts
RELEASE = 0.50       # seconds to come back after a line ends
MERGE_GAP = 0.35     # gaps shorter than this inside a scene stay ducked


def decode(path):
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(SR), "-ac", "2", "-f", "f32le", "-"])
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64)


def voice_intervals():
    rows = json.loads(TIMINGS.read_text())
    blocks = sorted((r["start"], r["end"]) for r in rows)
    merged = []
    for a, b in blocks:
        if merged and a - merged[-1][1] < MERGE_GAP:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return merged


def duck_envelope(blocks):
    """1 = ducked, 0 = open; cosine ramps before and after each block."""
    t = np.arange(N) / SR
    gate = np.zeros(N)
    for a, b in blocks:
        up0, up1 = a - ATTACK, a
        down0, down1 = b, b + RELEASE
        g = np.zeros(N)
        m = (t >= up0) & (t < up1)
        g[m] = 0.5 - 0.5 * np.cos(np.pi * (t[m] - up0) / (up1 - up0))
        g[(t >= up1) & (t <= down0)] = 1.0
        m = (t > down0) & (t < down1)
        g[m] = 0.5 + 0.5 * np.cos(np.pi * (t[m] - down0) / (down1 - down0))
        gate = np.maximum(gate, g)
    return gate


def write_wav24(path, x):
    v = np.round(np.clip(x, -1, 1).reshape(-1) * 8388607).astype(np.int32)
    u = v.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(SR)
        w.writeframes(u.tobytes())


def main():
    src = decode(MUSIC)
    if len(src) < N:
        raise SystemExit(f"{MUSIC.name} is {len(src) / SR:.2f} s, need {TOTAL} s")

    mix = src[:N].copy()
    t = np.arange(N) / SR
    gain = np.ones(N)
    m = t < FADE_IN
    gain[m] *= np.sin(0.5 * np.pi * t[m] / FADE_IN)
    t0 = TOTAL - FADE_OUT
    m = (t >= t0) & (t < TOTAL)
    gain[m] *= np.cos(0.5 * np.pi * (t[m] - t0) / FADE_OUT)
    gain[t >= TOTAL] = 0.0
    mix *= gain[:, None]
    mix *= PEAK / np.abs(mix).max()

    blocks = voice_intervals()
    gate = duck_envelope(blocks)
    ducked = mix * (1.0 - (1.0 - DUCK_GAIN) * gate)[:, None]
    write_wav24(OUT, ducked)

    print(f"voice blocks ({len(blocks)}): " + ", ".join(f"{a:.2f}-{b:.2f}" for a, b in blocks))
    print(f"peak {np.abs(ducked).max():.3f}  rms {20 * np.log10(np.sqrt(np.mean(ducked ** 2))):.2f} dBFS  "
          f"wrote {OUT.name} ({OUT.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
