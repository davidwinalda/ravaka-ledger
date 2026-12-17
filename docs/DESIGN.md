# Design

## The claim

An always-on agent should remember by **replaying**, not by **retrieving**.

Retrieval assumes the query is a good enough key for the memory. It often is
not: the relevant fact may be in a chunk that does not share words with the
question, split across two events, or only meaningful in sequence. Summaries
assume the compressor knows what will matter later. It cannot.

A long-context model removes both guesses. The ledger keeps the raw history;
each request sends all of it. The price is tokens, which is exactly what a 4M
model makes cheap.

## The ledger

One JSONL file, one event per line, hash-chained:

```json
{
  "seq": 42,
  "ts": "2026-12-16T08:00:00.000Z",
  "kind": "tool_result",
  "source": "tool:shell",
  "content": "$ python3 -m unittest ...",
  "meta": {"tool_call_id": "call_1", "exit_code": 1},
  "id": "E000042",
  "prev_hash": "...",
  "hash": "..."
}
```

`hash = sha256(prev_hash + canonical_json(body))`. Editing any past event breaks
the chain from that event onward, and `Ledger.reload()` refuses to open a broken
ledger. Receipts are only meaningful if the thing they point at cannot change.

Event kinds: `user`, `assistant`, `tool_result`, `observation`, `screen`, `note`,
`system`. `observation` covers workspace snapshots and environment state;
`screen` is the computer-use frame stream (text stand-in in the demo).

## Receipts

`E000042` points at an event; `E000042:L10-L14` at lines 10 to 14 (1-based,
inclusive). Validation checks existence and bounds. The `finish` tool is
rejected if any receipt fails, and the rejection is fed back into the ledger so
the model can correct itself.

This is the difference between "the model said it" and "the model showed where
it read it". It also makes the demo falsifiable: a wrong answer with a valid
receipt is a prompt problem, a right answer with an invalid receipt is an audit
failure.

## Prefix stability and caching

`to_messages()` is a pure function of the event list in order. Appending never
changes earlier messages; the test suite asserts this. Combined with a stable
`x-session-id`, the Savant prefix cache can reuse the entire previous context and
only process the delta. Long-context products that rewrite or reorder history
lose this; the ledger cannot.

## Budget

`check_budget()` raises `ContextOverflow` when the estimated request exceeds the
configured budget. It never truncates. Truncation is the failure mode this
project exists to avoid; if a session outgrows the window, the honest options are
to split the session or shrink what a tool returns, and the error says so.

## Baselines

- **BM25** over fixed-size chunks (30 lines, 5 overlap): the standard retrieval
  answer, implemented fairly.
- **Recent window**: the standard fallback when context is short.

The comparison is per question, with receipt validity reported separately from
answer score.

## Security

- Tools are bound to one workspace; every path is resolved and checked, so
  `../` and symlinks cannot escape.
- Shell commands run with the workspace as cwd and a timeout.
- Tool output is truncated at a known boundary, never summarized silently.
- The ledger is local; nothing is uploaded except the model request itself.

## What this is not

- Not a full agent harness: it is the memory and observation layer.
- Not a benchmark of Savant: the demo questions are small and hand-built.
- Not a claim that retrieval is never useful: it is a claim that for an
  always-on agent with a 4M window, retrieval should be the fallback, not the
  architecture.
