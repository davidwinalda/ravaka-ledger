# Ravaka Ledger

**It never compacts.** Memory for always-on agents as an **append-only context
ledger**: every message, tool call, tool result and screen observation is kept
verbatim, and every model request replays the whole history. Answers must carry
**receipts** that resolve back to exact ledger lines.

Built for the [Contextmaxxing Competition](https://subq.ai/contextmax) with
SubQ Savant (`subq-savant-1.4`, 4M-token context).

More: [using it](docs/USING.md) · [research notes](docs/RESEARCH.md) ·
[design](docs/DESIGN.md) · [submission checklist](docs/SUBMISSION.md).

## Why

An always-on colleague has one hard problem: continuity. The usual answer is
retrieval (embed chunks, fetch the top-k, hope the right slice comes back) or
summarization (compress the past, lose the detail). Both are guesses about what
matters. With a 4M-token window, the agent can stop guessing: keep everything,
replay everything, and prove an answer by pointing at the exact event and line.
Nothing is summarised, embedded, evicted or compacted — the history only grows,
and the model re-reads all of it.

That is only possible with a long-context model. This project is deliberately
shaped so that a 32k model cannot do the job.

## What it costs

Replaying everything sounds expensive; caching makes it one full read plus
small deltas. In the 1.9M-token run, the 7-turn task read 13,329,979 prompt
tokens but **86% came from cache** — uncached input was 1,905,851 tokens, about
one full pass over the notebook. The ledger is bounded by the window (the demo
keeps a 3.6M-token budget), so the curve never runs away: a session is scoped to
its task, and "never compacts" means within that session.

## How it uses Savant

- **Whole-ledger requests.** Each turn sends the complete ledger in one Chat
  Completions request: no chunking, no embedding, no summary, no compaction.
- **Reasoning model, reasoned prompts.** Savant always reasons; the system
  prompt gives it complete material and one task instead of chain-of-thought
  hints. Temperature is never sent (Savant fixes it at 1).
- **Native tools.** The agent uses function calling (`shell`, `read_file`,
  `write_file`, `list_files`, `finish`).
- **Structured recall.** Recall answers use JSON-schema structured outputs with
  `answer`, `receipts`, `confidence`.
- **Prompt caching.** A stable `x-session-id` and a stable prefix (the ledger is
  append-only, old events never re-render) let the cache reuse the long prefix
  across turns. The demo reports cache hit rate from
  `usage.prompt_tokens_details.cached_tokens`.
- **Paced, resumable requests.** A token bucket keeps requests under the API's
  tokens-per-minute limit and a 429 is retried after the window instead of
  ending the run. If a session stops anyway, `demo --resume <run-id>` continues
  it: the ledger and the workspace are the whole state, so there is no
  checkpoint to load and the next request simply re-reads everything already
  written.

## Quickstart

No dependencies beyond Python 3.11+.

```bash
# offline: scripted model replies, so the harness runs without a key
python3 -m ravaka_ledger.cli demo --scale 5000

# live: real Savant answers
export SUBQ_API_KEY="..."
python3 -m ravaka_ledger.cli demo --live --scale 5000

# continue a session that stopped (crash, rate limit, killed process)
python3 -m ravaka_ledger.cli demo --resume <run-id> --live

# inspect a run
python3 -m ravaka_ledger.cli stats runs/<timestamp>/ledger.jsonl
python3 -m ravaka_ledger.cli verify runs/<timestamp>/ledger.jsonl
python3 -m ravaka_ledger.cli show runs/<timestamp>/ledger.jsonl --limit 5
```

Tests:

```bash
python3 -m unittest discover -s tests -v
```

## Optional: use with coding agents (MCP)

Everything above works exactly as before. If you use a coding agent that speaks
MCP — Goose, Pi or OpenCode — you can also give it the ledger as a local
stdio memory tool (no network server, no dependencies):

```bash
python3 -m ravaka_ledger.mcp --ledger .ravaka/ledger.jsonl
```

The agent gets `ledger_append`, `ledger_read`, `ledger_verify` and
`ledger_receipt`, plus a readable `ledger://current` resource. This is
cooperative memory (the model chooses when to call the tools); it does not
replace the agent's own context or automatic full-ledger replay. Config
snippets for Goose, Pi and OpenCode, agent instructions and limits:
[docs/MCP.md](docs/MCP.md).

## The demo

`demo/workspace` is a small billing library with a failing test. A run copies it
into `runs/<timestamp>/workspace`, snapshots every text file into the ledger,
lets the agent investigate and fix the bug, then asks a set of recall questions
in three modes:

| Mode | What the model sees |
|---|---|
| `full` | the complete ledger, one request |
| `rag` | BM25 top-k chunks only |
| `recent` | the most recent ~120k tokens only |

Every answer must return receipts. The report checks each receipt against the
ledger, so an answer can be right and still fail the audit.

`--scale N` adds a generated `data/archive.csv` with N rows and a unique maximum
discount buried in the middle. The archive question can only be answered by
reading all of it; top-k retrieval has no way to know which row holds the global
maximum.

## The viewer

A local Next.js viewer renders every run in `runs/`: first the plain-language
explanation (what goes in, what comes out, what was measured), then the session
timeline with clickable receipts, the finish-receipt audit, the memory test and
the cache/usage numbers. See [docs/USING.md](docs/USING.md) for a walkthrough.

```bash
cd viewer
pnpm install
pnpm dev
```

Open the printed URL (Next picks the next free port). The viewer reads `../runs`
by default; set `RUNS_DIR` to point elsewhere. Built with Next.js App Router,
Tailwind CSS 4 and shadcn/ui.

## Architecture

```
Agent events ──► Ledger.append ──► ledger.jsonl (hash-chained, append-only)
                                        │
                                        ▼
                         to_messages(full history)  ← stable prefix
                                        │
                                        ▼
                     SubQ Savant (4M context, tools, JSON schema)
                                        │
                    tool calls / answers with receipts
                                        │
                                        ▼
                     receipts.py: E000042:L10-L14 must resolve
```

- `ravaka_ledger/events.py` – hash-chained ledger
- `ravaka_ledger/receipts.py` – receipt parsing and validation
- `ravaka_ledger/context.py` – ledger-to-messages rendering, budget
- `ravaka_ledger/savant.py` – dependency-free SubQ client + mock
- `ravaka_ledger/tools.py` – workspace-bound tools and schemas
- `ravaka_ledger/agent.py` – the full-replay agent loop
- `ravaka_ledger/rag.py` – BM25 and recent-window baselines
- `ravaka_ledger/eval.py` – recall audit and report
- `ravaka_ledger/mcp.py` – optional stdio MCP server for coding agents

## Limits

- The screen stream in the standalone demo is a text stand-in for live screen
  observations (VNC frames and DOM snapshots).
- Token estimates use a ~3 chars/token heuristic before the request; exact
  counts come back in `usage`.
- The ledger never drops events. Over the budget, the run stops with an error
  and a clear message instead of silently forgetting.

## Demo film — sound & narration credits

The launch film `demo-video/renders/ravaka-ledger-demo.mp4` uses the following
third-party sound assets. Full details and license links are also kept in
[`demo-video/assets/audio/CREDITS.md`](demo-video/assets/audio/CREDITS.md).

- **Music:** “Easy Lemon” Kevin MacLeod (incompetech.com), licensed under
  [Creative Commons: By Attribution 4.0](https://creativecommons.org/licenses/by/4.0/).
  Source: <https://incompetech.com/music/royalty-free/mp3-royaltyfree/Easy%20Lemon.mp3>.
  Changes: trimmed to 82.8 s, 0.4 s fade-in, 4 s fade-out, level-normalized, and
  ducked under narration.
- **Paper rustle SFX:** “Papers Rustling” by f4ngy, licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Source: <https://freesound.org/people/f4ngy/sounds/240789>.
  Changes: excerpted and trimmed.
- **Whoosh SFX:** “Deep Whoosh #1” by Kinoton, CC0 1.0 —
  <https://freesound.org/people/Kinoton/sounds/351256>.
- **Click SFX:** “Tic Toc Click” by Breviceps, CC0 1.0 —
  <https://freesound.org/people/Breviceps/sounds/448081>.
- **Hit SFX:** “LowHit_01.wav” by Faulkin, CC0 1.0 —
  <https://freesound.org/people/Faulkin/sounds/336495>.
- **Narration:** synthesized with the Microsoft neural voice `en-US-BrianNeural`
  via `edge-tts`; no third-party recording.
- **UI screenshots:** captured from this repo's own viewer.

When sharing the film, include the two CC BY 4.0 credits (Easy Lemon and Papers
Rustling) in the post or video description so attribution travels with it.

## License

MIT.
