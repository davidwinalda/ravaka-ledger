# Using Ravaka Ledger

This is a local tool for reading what an always-on agent did. It is not a chat
app: the agent works, the ledger records, and this viewer lets you check the
record.

## 1. Open a session

```bash
cd viewer
pnpm install
pnpm dev
```

Open the URL Next prints. The home page explains what the project is in plain
language, then lists every session in `../runs/` in two groups: **real runs**
(the AI actually did the work) and **practice runs — no AI** (folded away, because
their answers are scripted). Pick a session and you get four things:

| Tab | What it answers |
|---|---|
| **Story** | What happened, in order. Every message, tool call and screen. |
| **Evidence** | Which ledger lines each closing claim points to, resolved one by one. |
| **Memory test** | The same questions answered from the whole notebook, from search, and from the last few minutes. |
| **Cost** | How many tokens each turn read and how much came from the cache. |

A receipt like `E000032:L4-L7` is a link: it opens the event and highlights
those exact lines. If a receipt cannot be resolved, it is shown in red and does
not count as proof.

## 2. Record a session

From the repo root:

```bash
python3 -m ravaka_ledger.cli demo --live --scale 5000
```

`--scale` adds a generated `data/archive.csv` with that many rows. Use `0` for
the small fixture, `5000` for a ~46k-token ledger, `20000` for a ~177k-token
ledger, or `100000` for a ledger past a million tokens in one request. Drop
`--live` to run against the scripted mock model (no API key, no cost); those
sessions land under **Practice runs — no AI**. The session appears in the viewer
automatically; every page re-reads `runs/` on each request.

### If a run stops early

A crash, a rate limit or a killed process needs no special recovery:

```bash
python3 -m ravaka_ledger.cli demo --resume 20261216T110234Z --live
```

The ledger file and the workspace on disk are the agent's whole state, so
resuming just opens them and keeps going: the goal is not appended twice, the
next request re-reads every event written before the stop, and the report is
rewritten in place with `"resumed": true`. Large ledgers are also paced under
the API's tokens-per-minute limit, and a 429 is retried after the window
instead of ending the run.

## 3. Point it at your own agent

The viewer only needs a folder with a `ledger.jsonl` (and optionally a
`results.json`):

```bash
RUNS_DIR=/path/to/sessions pnpm dev
```

Each line of `ledger.jsonl` is one event:

```json
{
  "id": "E000001",
  "seq": 1,
  "ts": "2026-12-16T08:41:45.528Z",
  "kind": "user",
  "source": "operator",
  "content": "Fix the failing billing test.",
  "meta": {},
  "prev_hash": "0000…0000",
  "hash": "9f2c…"
}
```

To write one from Python, use the ledger directly:

```python
from ravaka_ledger.events import Ledger

ledger = Ledger.create("runs/my-session/ledger.jsonl", session_id="my-session")
ledger.append("user", "operator", "Fix the failing billing test.")
ledger.append("tool_result", "shell", "2 tests, OK", {"exit_code": 0})
```

`kind` is free-form; the viewer gives special labels to `user`, `assistant`,
`tool_result`, `screen`, `observation`, `note` and `system`, and shows anything
else as-is.

## 4. Verify the chain

```bash
python3 -m ravaka_ledger.cli verify runs/<session>/ledger.jsonl
```

This re-reads the file from disk and recomputes every hash. Editing any past
line breaks the chain and the command reports the first event that no longer
matches. The viewer is a reader, not a source of truth: the chain is.

## Limits

- Local, single-user, no authentication. Do not expose it to the internet.
- The viewer reads files on the same machine as the Next server.
- Live runs cost real API tokens. The demo is a real agent doing a real task.
