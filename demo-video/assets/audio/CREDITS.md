# Sound & narration credits

Full credits for the demo film (`demo-video/`). The same attribution lives in the repo `README.md`; keep a short version in the X post / video description when publishing.

## Music — CC BY 4.0 (attribution required)

- **“Easy Lemon”** Kevin MacLeod (incompetech.com), licensed under Creative Commons: By Attribution 4.0 License, https://creativecommons.org/licenses/by/4.0/. Source: https://incompetech.com/music/royalty-free/mp3-royaltyfree/Easy%20Lemon.mp3
- Used as `assets/audio/music/easy-lemon.mp3`; **changes**: trimmed to 82.8 s, 0.4 s fade-in, 4 s fade-out, peak-normalized, lowered ~7.5 dB under narration, baked into `assets/audio/bgm-easy-lemon-bed.wav` by `scripts/build_bgm_bed.py`.

## Sound effects

- **“Papers Rustling”** by f4ngy, CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/ — source https://freesound.org/people/f4ngy/sounds/240789 — **changes**: excerpted/trimmed for the scene-1 collapse (`assets/audio/sfx-paper.mp3`).
- **“Deep Whoosh #1”** by Kinoton, CC0 1.0 — https://creativecommons.org/publicdomain/zero/1.0/ — source https://freesound.org/people/Kinoton/sounds/351256 (`assets/audio/sfx-whoosh.mp3`).
- **“Tic Toc Click”** by Breviceps, CC0 1.0 — https://creativecommons.org/publicdomain/zero/1.0/ — source https://freesound.org/people/Breviceps/sounds/448081 (`assets/audio/sfx-click.mp3`).
- **“LowHit_01.wav”** by Faulkin, CC0 1.0 — https://creativecommons.org/publicdomain/zero/1.0/ — source https://freesound.org/people/Faulkin/sounds/336495 (`assets/audio/sfx-hit.mp3`).

## Narration

- `assets/audio/voice/*.wav`: synthesized with the Microsoft neural voice `en-US-BrianNeural` via `edge-tts` (no account, no third-party recording). Script and slot timings live in `scripts/build_voice.py`; pace is relaxed (−10 % to −3 % rate, no time-stretch).

## Visuals

- Product UI screenshots in `assets/ui/` are captured from this repo's own viewer (`viewer/` on localhost:4317); no third-party imagery.
