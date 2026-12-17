# Submission checklist

## Deadline

Friday, Dec 18, 2026, 11:59 p.m. PT = **Saturday, Dec 19, 14:59 WIB**. The X post
and the entry form must both be in by then.

## Final submission record

Submitted **2026-12-17** (WIB), entry form confirmation: “entry received”.

| Item | Final value |
|---|---|
| X entry post | <https://x.com/davwinx/status/2133459048658006427> (`@davwinx`) |
| Live UI demo | <https://ravaka-ledger-viewer.vercel.app> (3 real runs, Vercel Hobby) |
| Public repo | <https://github.com/davidwinalda/ravaka-ledger> |
| Repo commit at submission | `f2b8d56` (includes the MCP option `194f993`) |
| Demo video | `demo-video/renders/ravaka-ledger-demo.mp4` (82.8 s, 1920×1080) |
| Entry form | <https://subq.ai/contextmax#entry-form> — submitted |
| Reminder | Keep the repo public until winners are announced (week of Dec 21). |


## What the rules require

- [x] Project uses Savant through the SubQ API, OpenCode or Vercel (we call
      `https://api.subq.ai/v1` directly, model `subq-savant-1.4`).
- [x] Public code repository, any license, README explains how Savant is used.
- [x] X post from a public account with: repo link, demo video or screenshots,
      `@subquadratic` tag, `#BuiltWithSavant` and `#contest`.
- [x] Entry form at subq.ai/contextmax with name, email, X handle, country,
      post link, repo link, team members, 18+ confirmation.
- [ ] Up to 3 entries; each needs its own post and form. One is enough.

## Pre-flight

```bash
git status                      # clean
git check-ignore .env reference runs   # all ignored
python3 -m unittest discover -s tests -v
python3 -m ravaka_ledger.cli demo --live --scale 5000
```

- [ ] `.env` is not committed (`git check-ignore .env`).
- [ ] `reference/` and `runs/` are not committed.
- [ ] README has a "How it uses Savant" section.
- [ ] LICENSE present.
- [ ] Demo video uploaded somewhere public and linked in the post/README.

## Which prizes this targets

- **Best Agent Workflow / Grand Prize**: an always-on agent that remembers by
  full replay instead of retrieval, with auditable receipts.
- **Most Viral**: the launch post is the same entry; the demo has to be
  legible in ten seconds.

Judging criteria and where the project answers them:

| Criterion | Evidence |
|---|---|
| Use of long context | one request carries the whole ledger, over a million tokens of it; a 32k model cannot replay it; aggregation question over the archive |
| Technical execution | 21 tests, hash-chained ledger, receipt validation, cache-aware prefix, rate-limit pacing, resume from the ledger, no external deps |
| Usefulness | continuity for an always-on colleague; receipts make answers auditable |
| Originality | memory as verbatim replay + receipts, not RAG or summaries |

## X post drafts

Tight (fits with one link):

> Chat assistants forget. Ravaka Ledger doesn't — it never compacts: every
> agent step is kept verbatim and replayed to @subquadratic Savant in one
> request (1.9M tokens in the latest run). Answers must cite receipts that
> resolve to exact ledger lines. #BuiltWithSavant #contest
> github.com/davidwinalda/ravaka-ledger

Longer version:

> Built Ravaka Ledger for #contest: an always-on agent that remembers by
> replaying its entire history to @subquadratic Savant (4M context) instead of
> guessing with RAG. Every answer carries receipts (E000042:L10-L14) that must
> resolve against a hash-chained ledger, or the answer is rejected.
> Latest run: a 1.9M-token request, nearly half of Savant's 4M window.
> Full context: 9/9 recall, 100% receipts
> valid, 86% prompt-cache hit. Search-first baseline: 33%. Last-few-minutes
> baseline: 61%.
> One session hit the rate limit mid-run; it resumed from its own ledger and
> finished. #BuiltWithSavant

Attach the final 82.8-second demo video
(`demo-video/renders/ravaka-ledger-demo.mp4`). Tag `@subquadratic` in the video
too.

Final posted thread (2026-12-17): entry post T1 (video + repo link + tags), then
replies on the idea, receipts, Savant usage, memory-test results, MCP support,
the live viewer link, and the CC BY 4.0 sound credits.

## Demo video shot list (60-75s)

1. **0-5s hook** – "Your always-on agent has amnesia."
2. **5-15s** – show `ledger.jsonl`, `verify` (hash chain intact).
3. **15-35s** – run the live demo: the agent reads the whole workspace in one
   request, finds the bug, fixes it, tests pass.
4. **35-50s** – the receipts table: every claim points at an event and line.
5. **50-65s** – the recall table: full vs RAG vs recent.
6. **65-75s** – end card: one-line claim, repo link, CTA.

Recording tips: big font, no secrets on screen, blur `.env` if it appears, and
show the terminal output rather than slides.

## Entry form fields

- Project name: Ravaka Ledger
- Short description (<=500 chars):
  "An append-only context ledger for always-on agents. Every message, tool call,
  tool result and screen observation is kept verbatim and replayed to SubQ Savant
  in one request. Answers must cite receipts that resolve to exact ledger lines,
  so memory is auditable instead of a retrieval guess. Includes a hash-chained
  ledger, a Savant client with native tools and structured outputs, and a recall
  audit against BM25 and recent-window baselines."
- Public repo: the GitHub URL
- X post: the post URL
