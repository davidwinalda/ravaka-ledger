# Ravaka Ledger viewer

A local Next.js viewer for the sessions written by the Python harness in the
repo root.

- **Home** lists every session with the agent's conclusion, its memory
  comparison and whether its receipts resolve.
- **Story** is every event in order. Cited lines are highlighted.
- **Evidence** resolves the closing receipts one by one and shows the exact
  lines behind each claim.
- **Memory test** is the same questions answered from the whole ledger, from
  BM25 search and from the last few turns.
- **Cost** shows the prompt and cached tokens per turn.

```bash
pnpm install
pnpm dev
```

The viewer reads `../runs` by default. Set `RUNS_DIR` to point at another folder:

```bash
RUNS_DIR=/path/to/runs pnpm dev
```

A receipt like `E000032:L4-L7` is a link. It opens the Story tab, expands the
event and highlights those lines. If the receipt cannot be resolved it is shown
in red and does not count as proof.

See [`../docs/USING.md`](../docs/USING.md) for the full walkthrough, including
how to record a session and how to point the viewer at your own agent.

Stack: Next.js App Router, TypeScript, Tailwind CSS 4, shadcn/ui.
