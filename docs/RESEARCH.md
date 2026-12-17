# Research notes

The short version of why this project looks the way it does.

## The competition

[subq.ai/contextmax](https://subq.ai/contextmax) and the
[official rules](https://subq.ai/contextmax/rules). Deadline Dec 18, 2026,
11:59 p.m. PT. Judged on:

1. **Use of long context** – does it depend on Savant reading a large context
   in one request, in a way a short-context model with retrieval could not
   match? (Tie-breaker.)
2. **Technical execution**
3. **Usefulness**
4. **Originality**

The judges' own warning decides the strategy: "If your project would work just
as well on a small context model, it won't win." Categories are Grand Prize,
Best Coding Application, Best Document Intelligence, Best Agent Workflow and
Most Viral.

## What Savant can do

From [docs.subq.ai](https://docs.subq.ai):

- 4M-token context, text output, image input.
- Reasoning is always on (`low` / `high` / `max`); temperature is fixed at 1.
- Chat Completions and Responses; function calling; JSON-schema structured
  outputs; file inputs (PDF inline, uploads up to 50 MiB); Conversations API.
- Prompt caching reuses a stable prefix; send the same `x-session-id` or
  `prompt_cache_key` across turns.

Design consequences: give the model complete material and a crisp task, use
schemas for machine-readable answers, never send a temperature, and keep the
prompt prefix stable so the cache pays off.

## The premise

Always-on agents accumulate long histories, yet most keep their context small
through retrieval, summaries, or trimming old tool output. Each of those is a
place where a 4M-token context window could instead read everything. The idea
is to keep one append-only notebook and replay it in full, with receipts that
prove every claim against the exact line it came from.

## Idea matrix

| Idea | Long-context dependence | Feasibility | Usefulness | Originality |
|---|---|---|---|---|
| **Ledger: memory by full replay + receipts** | 10/10 | medium | high | high |
| Whole-observation computer-use agent | 10/10 | medium-low | high | high |
| Code archaeology harness | 8/10 | high | high | medium |
| Document intelligence over a huge corpus | 9/10 | high | medium-high | medium-low |
| Playable incident war room | 9/10 | low | medium | high |

Chosen: the ledger, demonstrated through whole-observation computer use. It is
the only idea that turns the always-on property itself into a
long-context requirement, and it produces an auditable artifact instead of a
demo trick.

## Competitor shape

Richard Rabbat's launch post lists the archetypes judges expect: code
archaeology, diligence over filings, construction claims, an incident war room.
Most entries will be a *reader* over a big pile of documents. This project is
an *actor* with a computer that remembers what it did – a different category,
which is the point of "sedikit lebih beda lebih baik".
