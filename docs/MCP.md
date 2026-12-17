# Use Ravaka Ledger with coding agents (MCP)

This is an **optional** integration. The demo, viewer and Savant replay work
without it. If you use a coding agent that speaks
[MCP (Model Context Protocol)](https://modelcontextprotocol.io) — Goose, Pi or
OpenCode, for example — this gives the agent a shared, append-only, hash-chained
memory it can write to and read back verbatim.

No dependencies and no network server: the agent starts a local Python process
and talks to it over stdio (stdin/stdout). Nothing listens on a port.

## Try it in 30 seconds

From the repo root:

```bash
# any MCP client can speak to this on stdio; this is a quick manual check
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  | python3 -m ravaka_ledger.mcp --ledger .ravaka/ledger.jsonl
```

The ledger file defaults to `.ravaka/ledger.jsonl` in the current directory;
override it with `--ledger PATH` or `RAVAKA_LEDGER_PATH`. A new ledger takes its
session id from `--session-id`, then `RAVAKA_SESSION_ID`, then the parent folder
name.

## What the agent gets

| MCP surface | What it does |
|---|---|
| `ledger_append` | Append one immutable event (`kind`, `content`, optional `source`, `meta`). Returns the event id like `E000042`, its hash, and a receipt. |
| `ledger_read` | Read the ledger verbatim, oldest to newest, with 1-based line numbers (`L1: ...`). No arguments = whole ledger; `start_event` / `end_event` slice by event number. |
| `ledger_verify` | Re-read the file from disk and recompute every hash. Reports the first broken event if the chain is not intact. |
| `ledger_receipt` | Resolve `E000042` or `E000042:L10-L14` to its exact excerpt and say whether it is valid. |
| resource `ledger://current` | The complete ledger as readable numbered text. |
| resource template `ledger://event/{event_id}` | One event by id. |

Protocol: JSON-RPC 2.0 over newline-delimited stdio, MCP versions `2025-06-18`,
`2025-03-26` and `2024-11-05`. Logs go to stderr only.

## Configure Goose

Goose extensions are MCP servers. Add a **Command-line Extension**:

```bash
goose configure
# Add Extension → Command-line Extension
# Command: python3 -m ravaka_ledger.mcp --ledger .ravaka/ledger.jsonl
```

Or add it to `~/.config/goose/config.yaml` (use an absolute ledger path so
Goose finds it from any working directory):

```yaml
extensions:
  ravaka:
    name: Ravaka Ledger
    type: stdio
    cmd: python3
    args: ["-m", "ravaka_ledger.mcp", "--ledger", "/abs/path/to/project/.ravaka/ledger.jsonl"]
    enabled: true
    timeout: 300
```

Or enable it for one session:

```bash
goose session --with-extension "python3 -m ravaka_ledger.mcp --ledger .ravaka/ledger.jsonl"
```

The four `ledger_*` tools appear alongside the other Goose tools, and the model
can call them from its first turn.

## Configure Pi

Pi has built-in MCP support. Project config: `.pi/mcp.json`. Global config:
`~/.pi/agent/mcp.json`.

```json
{
  "$schema": "https://pi.dev/schemas/mcp.schema.json",
  "mcpServers": {
    "ravaka": {
      "command": "python3",
      "args": ["-m", "ravaka_ledger.mcp", "--ledger", ".ravaka/ledger.jsonl"],
      "description": "Append-only, hash-chained memory ledger with verifiable receipts",
      "exposure": "direct"
    }
  }
}
```

Or from the shell (run in your project directory):

```bash
pi mcp add ravaka \
  --cwd "$PWD" \
  --exposure direct \
  --description "Append-only, hash-chained memory ledger with verifiable receipts" \
  -- python3 -m ravaka_ledger.mcp --ledger "$PWD/.ravaka/ledger.jsonl"
pi mcp list
```

`pi mcp list` should print `ravaka: connected, 4 tools (direct, global)` and
`tools: ledger_append, ledger_read, ledger_verify, ledger_receipt`. This exact
command was verified with Pi 1.9.1.

If you edit `.pi/mcp.json` by hand instead, the same server entry looks like
the JSON above; then inside Pi run `/mcp` and confirm the exposure is
**direct**. Pi's default MCP exposure is `codemode`: the tools exist but are
only reachable from scripts, not declared to the model. `"exposure": "direct"`
puts `mcp__ravaka__ledger_append`, `mcp__ravaka__ledger_read`,
`mcp__ravaka__ledger_verify` and `mcp__ravaka__ledger_receipt` directly in the
tool list. Project config is read after Pi trusts the project.

## Configure OpenCode

From the repo root (so `python3 -m ravaka_ledger.mcp` is importable):

```bash
opencode mcp add ravaka \
  --env PYTHONPATH="$PWD" \
  -- python3 -m ravaka_ledger.mcp --ledger "$PWD/.ravaka/ledger.jsonl"
```

That writes the project config in `opencode.json` / `opencode.jsonc`:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "ravaka": {
        "type": "local",
        "command": [
          "python3", "-m", "ravaka_ledger.mcp",
          "--ledger", "/abs/path/to/project/.ravaka/ledger.jsonl"
        ],
        "environment": {
          "PYTHONPATH": "/abs/path/to/repo"
        },
        "enabled": true
      }
    }
  }
}
```

Omit `environment` when the ledger package is already importable.

## Tell the agent when to use it

MCP tools are **cooperative**: the server only records what the model asks it to
record. Nothing is captured automatically. Add a short instruction to the file
your agent reads (for example `AGENTS.md`, Goose instructions/hints, or Pi's
project instructions):

```text
You have a Ravaka Ledger MCP server: ledger_append, ledger_read,
ledger_verify, ledger_receipt.
- When history is not in your context, call ledger_read before guessing.
- After each turn, call ledger_append with the user's message (kind="user"),
  your reply (kind="assistant"), and any tool result worth keeping
  (kind="tool_result", source="tool:<name>").
- Cite claims from the ledger as [E000042] or [E000042:L10-L14], and check
  citations with ledger_receipt.
- Never edit .ravaka/ledger.jsonl directly; the hash chain will expose it.
```

A typical loop:

```text
user asks a question
  → agent calls ledger_read (whole ledger or an event range)
  → agent answers and cites [E000042:L10-L14]
  → agent calls ledger_append for the user message, its reply, tool results
  → ledger_verify proves the chain is intact
  ➜ ledger_receipt resolves every citation to exact lines
```

Two agents pointed at the same `--ledger` path share one chain: the server
reloads from disk on every call and serialises appends with an advisory file
lock, so Goose and Pi can write to the same ledger without breaking it.

Runs created this way are normal `ledger.jsonl` files. Point the viewer at the
folder (`RUNS_DIR=/path/to/sessions pnpm dev` inside `viewer/`) to inspect them.

## Honest limits

- **Cooperative, not automatic.** The server does not see prompts or replies
  unless the model calls `ledger_append`. It adds portable, verifiable memory
  across agents; it does not replace the agent's own context window or force a
  full-ledger replay on every model call.
- **Large results may be shortened by the client.** Pi, for example, truncates
  text tool results over 20 KB around the middle. For big ledgers, read event
  ranges (`start_event` / `end_event`) or use the resource tools.
- **Local, single-user, no auth.** The ledger is a plain file on your machine
  opened through stdio. Do not expose it over a network.
- **Tested here:** the protocol tests in `tests/test_mcp.py` spawn the real
  stdio server and cover handshake, tools, resources, receipts, two concurrent
  clients sharing one ledger, and tamper detection. Live client check: Pi
  1.9.1 (`pi mcp list` → connected, 4 tools, direct, offers resources) and
  OpenCode 2.5.1 (`opencode mcp add` wrote the config above). The Goose snippet
  follows Goose's documented MCP extension config; run the command against your
  installed version to confirm.
