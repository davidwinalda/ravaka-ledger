# REVIEW — Ravaka Ledger launch film

Final check before submission. Everything below was measured on the files in this folder.

## Deliverable

`renders/ravaka-ledger-demo.mp4` — 82.8 s · 1920×1080 · 30 fps · H.264 + AAC 48 kHz stereo · 22.8 MB
Composition root: `index.html` (8 scene hosts on lane 1, captions on lane 2, music bed on lane 3, narration on lane 4, 14 SFX on lane 6).
Rebuild: `python3 scripts/build_voice.py && node scripts/build_captions.mjs && python3 scripts/build_bgm_bed.py`, then `hyperframes check` and `hyperframes render -o renders/ravaka-ledger-demo.mp4 --quality delivery`.
Pacing: the authored 69.0 s master is slowed 20% (<code>timeScale(1/1.2)</code> inside a paused wrapper timeline per scene); all scene hosts, captions, voice slots, music bed and SFX land on the 82.8 s cut (0–7.8 · 7.8–17.4 · 17.4–32.4 · 32.4–45.6 · 45.6–56.4 · 56.4–67.2 · 67.2–74.4 · 74.4–82.8).

## Checks

- `check --json`: `ok: true`, 0 errors in lint / runtime / layout / motion / contrast / craft / audio.
- Remaining warnings (accepted): `composition_file_too_large` and `timeline-track_too_dense` on `index.html`; 7 `text_below_floor` findings on intentional fine print (mono footers, tags, legend); 1 `line_unread` on the 0.79 s transition strip label (`OBSERVATION · workspace snapshot · 1 line`), which is only on screen while the blue strip slides in before the scene-2 flood; two layout `content_overlap` warnings at 55.82 s on `#s5-kicker` / `#s5-h2` (false positive: the dark sheet has already wiped over scene 5 — snapshot at 55.82 s is clean).
- Audio on the rendered MP4 (`audio <mp4> --json`): no warnings, no silence flagged; 376 spectral-flux onsets; tail ends 82.726 s.
- Loudness on the rendered MP4 (`ebur128=peak=true`): **−16.5 LUFS integrated**, LRA 2.5 LU, true peak **−1.3 dBFS**, 0 clipped samples.
- Narration clips: 18 clips, 67.5 s spoken, each 48 kHz stereo, loudness-matched to **−16.0 LUFS**, at a relaxed edge-tts rate of −10 % to −3 % (no atempo); RMS inside clips −19.6 to −18.0 dBFS.
- Music balance: Easy Lemon bed is ducked ~7.5 dB under every spoken block (cosine 0.22 s attack / 0.50 s release). Full-level music-only gaps measure −21.6 to −22.4 dBFS RMS (tail fade −23.9); under speech the bed sits ~−29.9 dBFS, so the voice leads by ~10 dB while speaking. Voice+music blocks measure −18.0 to −19.0 dBFS RMS.

## Narration (`scripts/build_voice.py` → `assets/audio/voice/`)

Voice: **en-US-BrianNeural** via `edge-tts` (run through `uvx`, no account). Edge-tts' ~0.5 s of head/tail silence is trimmed per clip; clips are placed on lane 4 in `index.html` (tags synced from `timings.json`) and listed in `assets/audio/voice/timings.json`.
Script and slots (82.8 s cut): 01-hook 0.36–7.61 · 02-reveal 8.10–17.27 · 03a 17.64–22.75 · 03b 22.80–25.69 · 03c 25.80–28.55 · 03d 28.80–30.87 · 04a 32.58–34.45 · 04b 34.86–38.60 · 04c 38.70–40.23 · 04d 41.10–43.87 · 05a 45.78–50.91 · 05b 51.00–56.24 · 06a1 56.58–58.60 · 06a2 58.78–60.77 · 06b 60.84–62.88 · 06c 62.94–65.23 · 07-cost 67.38–73.29 · 08-end 74.64–78.35. Rates: −10 % on most lines, −7 %/−6 %/−4 %/−3 % where the line is long (no clip stretched).
Captions (`scripts/build_captions.mjs` → `compositions/captions.html`) are the **verbatim transcript** of the narration: 41 cues, each clip's words chunked at natural breaks (curated `CHUNKS` table, max 37 chars, shortest hold 0.93 s, last cue ends 78.35 s), timed from edge-tts sentence boundaries and interpolated inside each sentence by character position. Joining every cue equals the spoken text exactly (asserted by the build). `build_voice.py` captures the sentence boundaries (via `scripts/tts_synth.py`) into `timings.json`; rebuild voice first, then captions, then the bed.

## Music & credits

Music: **“Easy Lemon” Kevin MacLeod (incompetech.com)**, licensed under Creative Commons: By Attribution 4.0, https://creativecommons.org/licenses/by/4.0/. Source `assets/audio/music/easy-lemon.mp3` is trimmed to 82.8 s by `scripts/build_bgm_bed.py` (0.4 s fade-in, 4 s fade-out, peak-normalized, ducking envelope baked in) into `assets/audio/bgm-easy-lemon-bed.wav`; `index.html` plays it at `data-volume="0.56"`.
No on-screen credit block on the end card: full attributions (creator, source link, license link, changes) live in the repo `README.md` and `assets/audio/CREDITS.md`, and a short credit is required in the X post/description so attribution travels with the video.

## Numbers used on screen (all from `runs/20261216T110234Z`)

33 events · 3,491,845 chars · ORD-7777 at line 50,001 of 100,001 · recall full 9/9 (1.00), BM25 top-8 3/9 (0.333), recent 5.5/9 (0.611, 1 timeout) · 5/5 closing claims with proof (17/17 receipts) · 100,000-row `archive.csv` · peak request 1,905,278 prompt tokens (~48 % of the 4M window) · total prompt 13,329,979 · cached 11,424,128 (86 %) · uncached 1,905,851 = one full read 1,903,189 + 2,662 new · finish receipts 17/17 · resumed session saved from a 429.
Tamper: E000006 `app/config.py` line 37→99 in a copy, chain breaks at E000006; copy removed after capture (`python3 scripts/tamper_demo.py 20261216T110234Z --remove`).

## Open items before submission

- Public GitHub repo (user creates) → push this folder; upload MP4; X post with video + repo link + `@subquadratic` `#BuiltWithSavant` `#contest` (include the Easy Lemon and Papers Rustling CC BY 4.0 credits in the post/description); entry form.
- Optional: Studio preview pass; swap voice by editing `VOICE`/`LINES` in `scripts/build_voice.py`, music by replacing `assets/audio/music/easy-lemon.mp3` in `scripts/build_bgm_bed.py`, then rerun the 3 build steps.
