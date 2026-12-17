"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import sys

from .context import SAVANT_CONTEXT_TOKENS, estimate_tokens, to_messages
from .demo import resume_demo, run_demo
from .events import Ledger, LedgerError


def _ledger(path: str) -> Ledger:
    return Ledger(path)


def cmd_demo(args) -> int:
    if args.resume:
        result = resume_demo(
            args.resume,
            runs_dir=args.runs_dir,
            max_steps=args.max_steps,
            use_rag=not args.no_rag,
        )
        print(f"\nSaved to {result['run_dir']}")
        return 0
    result = run_demo(
        live=args.live,
        runs_dir=args.runs_dir,
        max_steps=args.max_steps,
        use_rag=not args.no_rag,
        workspace_dir=args.workspace,
        scale=args.scale,
    )
    print(f"\nSaved to {result['run_dir']}")
    return 0


def cmd_stats(args) -> int:
    ledger = _ledger(args.ledger)
    stats = ledger.stats()
    stats["estimated_chat_messages"] = len(to_messages(ledger.events()))
    stats["estimated_request_tokens"] = estimate_tokens(to_messages(ledger.events()))
    stats["savant_context_limit"] = SAVANT_CONTEXT_TOKENS
    print(json.dumps(stats, indent=2))
    return 0


def cmd_verify(args) -> int:
    try:
        ledger = _ledger(args.ledger)
    except LedgerError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    problems = ledger.verify()
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        return 1
    print(f"OK: {len(ledger)} events, hash chain intact")
    return 0


def cmd_show(args) -> int:
    ledger = _ledger(args.ledger)
    events = ledger.events()
    if args.limit:
        events = events[-args.limit :]
    for event in events:
        print(f"[{event.id}] {event.ts} {event.kind} ({event.source})")
        print(event.content)
        print("-" * 72)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ravaka-ledger",
        description="Append-only context ledger for always-on agents.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="run the billing demo")
    demo.add_argument("--live", action="store_true", help="use the real SubQ API")
    demo.add_argument("--no-rag", action="store_true", help="skip the retrieval baselines")
    demo.add_argument("--max-steps", type=int, default=24)
    demo.add_argument("--runs-dir", default=None)
    demo.add_argument("--workspace", default=None)
    demo.add_argument(
        "--resume",
        default=None,
        metavar="RUN_ID",
        help="continue a stopped run from its own ledger (e.g. 20261216T110234Z)",
    )
    demo.add_argument(
        "--scale",
        type=int,
        default=0,
        help="rows in the generated archive.csv (0 = fixture only)",
    )
    demo.set_defaults(func=cmd_demo)

    stats = sub.add_parser("stats", help="ledger size and token estimate")
    stats.add_argument("ledger")
    stats.set_defaults(func=cmd_stats)

    verify = sub.add_parser("verify", help="check the hash chain")
    verify.add_argument("ledger")
    verify.set_defaults(func=cmd_verify)

    show = sub.add_parser("show", help="print ledger events")
    show.add_argument("ledger")
    show.add_argument("--limit", type=int, default=None)
    show.set_defaults(func=cmd_show)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
