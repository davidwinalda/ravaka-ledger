#!/usr/bin/env python3
"""Synthesize one line with edge-tts and print sentence boundary timings as JSON.

Run with: uvx --from edge-tts python scripts/tts_synth.py < job.json
Job JSON: {"text": ..., "voice": ..., "rate": 8, "media": "/path/out.mp3"}
Prints:   [{"type": "SentenceBoundary", "offset": sec, "duration": sec, "text": ...}, ...]
"""
import asyncio
import json
import sys

import edge_tts


async def main():
    job = json.load(sys.stdin)
    communicate = edge_tts.Communicate(job["text"], job["voice"], rate=f"{job['rate']:+d}%")
    audio = bytearray()
    bounds = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] in ("SentenceBoundary", "WordBoundary"):
            bounds.append({
                "type": chunk["type"],
                "offset": chunk["offset"] / 1e7,
                "duration": chunk["duration"] / 1e7,
                "text": chunk["text"],
            })
    with open(job["media"], "wb") as f:
        f.write(bytes(audio))
    print(json.dumps(bounds))


if __name__ == "__main__":
    asyncio.run(main())
