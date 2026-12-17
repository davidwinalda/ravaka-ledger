// Build compositions/captions.html from the voice narration script.
// Source of truth: assets/audio/voice/timings.json (written by build_voice.py).
// Every cue is verbatim text from the spoken line. Chunk breaks are curated per
// line (CHUNKS); times come from edge-tts sentence boundaries, interpolated
// inside each sentence by character position.
import fs from "node:fs";
import path from "node:path";

const HERE = import.meta.dirname;
const TIMINGS = path.resolve(HERE, "../assets/audio/voice/timings.json");
const OUT = path.resolve(HERE, "../compositions/captions.html");

// Verbatim caption chunks for every narration clip (chunks joined by a space
// must equal the clip's text exactly).
const CHUNKS = {
  "01-hook": [
    "An AI worker read",
    "a hundred thousand rows.",
    "Later, it only keeps a summary.",
    "The one row that matters? Gone.",
  ],
  "02-reveal": [
    "This is Ravaka Ledger.",
    "Every step is written down, verbatim.",
    "Nothing summarised.",
    "Nothing thrown away.",
    "Before every answer,",
    "it re-reads it all.",
  ],
  "03a-same-ai": [
    "Same AI. Same nine questions.",
    "Same grading. Only memory changes.",
  ],
  "03b-search-first": [
    "Search first: eight chunks,",
    "three out of nine.",
  ],
  "03c-last-minutes": [
    "Last few minutes:",
    "five and a half out of nine.",
  ],
  "03d-whole-notebook": [
    "The whole notebook: nine out of nine.",
  ],
  "04a-prove": [
    "It also has to prove its answers.",
  ],
  "04b-receipt": [
    "Every claim points to a receipt:",
    "an exact event and line.",
  ],
  "04c-click": [
    "Click it: the line lights up.",
  ],
  "04d-rejected": [
    "No matching line?",
    "The claim is rejected.",
  ],
  "05a-real-session": [
    "This is a real session",
    "on SubQ Savant:",
    "thirty-three steps,",
    "a hundred thousand rows.",
  ],
  "05b-one-request": [
    "One request carries",
    "one point nine million tokens —",
    "almost half the four million window.",
  ],
  "06a1-change": [
    "Change one value in a copy.",
  ],
  "06a2-becomes": [
    "Thirty-seven becomes ninety-nine.",
  ],
  "06b-caught": [
    "The ledger catches it at event six.",
  ],
  "06c-edited": [
    "This record was edited",
    "after it was written.",
  ],
  "07-cost": [
    "Reading everything sounds expensive?",
    "It reads in full once —",
    "then eighty-six percent",
    "comes from cache.",
  ],
  "08-end": [
    "One notebook. Every step.",
    "Every answer, with proof.",
  ],
};

const GAP = 0.04;       // dark gap before the next cue inside a clip
const MIN_HOLD = 0.45;  // never flash a caption shorter than this
const MAX_CHARS = 38;   // widest allowed cue

const clips = JSON.parse(fs.readFileSync(TIMINGS, "utf8"));
const norm = (s) => s.replace(/\s+/g, " ").trim();

function segments(clip) {
  const full = norm(clip.text);
  const sents = (clip.sentences && clip.sentences.length
    ? clip.sentences
    : [{ start: 0, end: clip.mediaDuration, text: full }]
  ).map((s) => ({ ...s })).sort((a, b) => a.start - b.start);
  for (let i = 0; i < sents.length; i++) {
    if (i > 0) sents[i].start = Math.max(sents[i].start, sents[i - 1].end);
    sents[i].start = Math.max(0, Math.min(sents[i].start, clip.mediaDuration));
    sents[i].end = Math.max(sents[i].start + 0.05, Math.min(sents[i].end, clip.mediaDuration));
    if (i < sents.length - 1) sents[i].end = Math.min(sents[i].end, sents[i + 1].start);
  }
  const segs = [];
  let cursor = 0;
  let ok = true;
  for (const s of sents) {
    const st = norm(s.text);
    const idx = full.indexOf(st, cursor);
    if (idx < 0) { ok = false; break; }
    segs.push({
      charStart: idx,
      charEnd: idx + st.length,
      start: clip.start + s.start,
      end: clip.start + s.end,
    });
    cursor = idx + st.length;
  }
  if (!ok || !segs.length) {
    return [{ charStart: 0, charEnd: full.length, start: clip.start, end: clip.end }];
  }
  return segs;
}

function timeAt(segs, ci, isEnd) {
  const probe = isEnd ? Math.max(ci - 1, 0) : ci;
  let seg = segs.find((s) => probe >= s.charStart && probe < s.charEnd);
  if (!seg) seg = probe < segs[0].charStart ? segs[0] : segs[segs.length - 1];
  const denom = Math.max(1, seg.charEnd - seg.charStart);
  const frac = Math.max(0, Math.min(1, (ci - seg.charStart) / denom));
  return seg.start + frac * (seg.end - seg.start);
}

const cues = [];
for (const clip of clips) {
  const full = norm(clip.text);
  const chunks = CHUNKS[clip.id];
  if (!chunks) throw new Error(`No caption chunks for clip ${clip.id}`);
  if (chunks.join(" ") !== full) {
    throw new Error(`Caption chunks for ${clip.id} do not match the spoken line:\n  "${chunks.join(" ")}"\n  "${full}"`);
  }
  const segs = segments(clip);
  let cursor = 0;
  for (const text of chunks) {
    const ci = full.indexOf(text, cursor);
    if (ci < 0) throw new Error(`Chunk not found in order: ${text}`);
    const start = timeAt(segs, ci, false);
    const end = timeAt(segs, ci + text.length, true);
    cues.push({ text, start, end, clipEnd: clip.start + clip.mediaDuration });
    cursor = ci + text.length;
  }
}

// Display times: small gap before the next cue when cues belong to the same clip.
for (let i = 0; i < cues.length; i++) {
  const c = cues[i];
  const next = cues[i + 1];
  const contiguous = next && Math.abs(next.start - c.end) < 0.06;
  c.displayStart = c.start;
  c.displayEnd = contiguous ? Math.max(c.start + MIN_HOLD, next.start - GAP) : c.end;
  if (c.displayEnd - c.displayStart < MIN_HOLD) c.displayEnd = c.displayStart + MIN_HOLD;
}

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const fmt = (n) => Number(n.toFixed(2)).toString();

const caps = cues
  .map((g, i) => {
    const dur = Math.max(0.2, g.displayEnd - g.displayStart);
    return `      <div id="cap-${i}" class="clip cap" data-start="${fmt(g.displayStart)}" data-duration="${fmt(dur)}"><span>${esc(g.text)}</span></div>`;
  })
  .join("\n");

const tweens = cues
  .map((g, i) => {
    const dur = Math.max(0.2, g.displayEnd - g.displayStart);
    const out = Math.max(0.01, dur - 0.09);
    return `      tl.fromTo("#cap-${i}", { opacity: 0 }, { opacity: 1, duration: 0.09, ease: "power2.out" }, ${fmt(g.displayStart)});
      tl.to("#cap-${i}", { opacity: 0, duration: 0.09, ease: "power2.in" }, ${fmt(g.displayStart + out)});`;
  })
  .join("\n");

const html = `<template>
  <style>
    #root {
      position: absolute;
      inset: 0;
      pointer-events: none;
    }
    #root .cap {
      position: absolute;
      left: 0;
      right: 0;
      bottom: 34px;
      height: auto;
      width: auto;
      display: flex;
      justify-content: center;
      padding: 0 120px;
      opacity: 0;
    }
    #root .cap span {
      display: inline-block;
      max-width: 1600px;
      background: #f4f4ed;
      color: #191b16;
      border: 1.5px solid #191b16;
      border-left: 8px solid #2334b8;
      box-shadow: 5px 5px 0 rgba(25, 27, 22, 0.16);
      padding: 10px 26px 12px 22px;
      font-family: "Montserrat", sans-serif;
      font-weight: 600;
      font-size: 34px;
      line-height: 1.24;
      letter-spacing: -0.005em;
      text-align: center;
      white-space: nowrap;
    }
  </style>
  <div id="root" data-composition-id="captions" data-width="1920" data-height="1080">
${caps}
  </div>
  <script>
    (() => {
      const tl = gsap.timeline({ paused: true });
${tweens}
      window.__timelines["captions"] = tl;
      tl.seek(0);
    })();
  </script>
</template>
`;

fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, html);
const shortest = Math.min(...cues.map((c) => c.displayEnd - c.displayStart));
const widest = Math.max(...cues.map((c) => c.text.length));
console.log(`captions.html → ${cues.length} cues, last ends ${cues.at(-1).displayEnd.toFixed(2)}s, shortest ${shortest.toFixed(2)}s, max chars ${widest}${widest > MAX_CHARS ? " (WIDE!)" : ""}`);
