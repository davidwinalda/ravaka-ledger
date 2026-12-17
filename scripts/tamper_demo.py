#!/usr/bin/env python3
"""Copy a recorded session, change one fact in the past, and show the damage.

This is the demo the viewer exists for: receipts can still resolve after a
tampered edit, but the hash chain cannot. Run it while the viewer is open.

    python3 scripts/tamper_demo.py --latest
    python3 scripts/tamper_demo.py --latest --remove

The copy is written to ``runs/tampered-<id>`` and never touches the original.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from ravaka_ledger.events import Ledger, LedgerError  # noqa: E402

RUNS = REPO_ROOT / "runs"
NEEDLE = "RETRY_WINDOW = 37"
REPLACEMENT = "RETRY_WINDOW = 99"


def newest_run_with(needle: str) -> Path:
    for run in sorted(RUNS.iterdir(), reverse=True):
        ledger = run / "ledger.jsonl"
        if not run.is_dir() or not ledger.exists():
            continue
        if needle in ledger.read_text(encoding="utf-8", errors="ignore"):
            return run
    raise SystemExit(f"no run contains {needle!r}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", nargs="?", help="run id (default: newest with the fact)")
    parser.add_argument("--latest", action="store_true", help="pick the newest run")
    parser.add_argument("--remove", action="store_true", help="delete the tampered copy")
    args = parser.parse_args()

    source = RUNS / args.run if args.run else newest_run_with(NEEDLE)
    if not source.exists():
        raise SystemExit(f"no such run: {source}")

    target = RUNS / f"tampered-{source.name}"
    if args.remove:
        shutil.rmtree(target, ignore_errors=True)
        print(f"removed {target.relative_to(REPO_ROOT)}")
        return 0

    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)

    ledger_path = target / "ledger.jsonl"
    text = ledger_path.read_text(encoding="utf-8")
    if NEEDLE not in text:
        raise SystemExit(f"{source.name} does not contain {NEEDLE!r}")
    ledger_path.write_text(text.replace(NEEDLE, REPLACEMENT, 1), encoding="utf-8")

    print(f"original: runs/{source.name}/ledger.jsonl")
    print(f"tampered: {target.relative_to(REPO_ROOT)}/ledger.jsonl")
    print(f"  one fact changed: {NEEDLE!r} -> {REPLACEMENT!r}")
    print()

    try:
        ledger = Ledger(ledger_path)
    except LedgerError as exc:
        print(f"FAIL: {exc}")
        problems = [str(exc)]
    else:
        problems = ledger.verify()
        for problem in problems:
            print(f"FAIL: {problem}")

    print()
    print("Open the session in the viewer and watch the banner turn red:")
    print(f"  http://localhost:4317/runs/{target.name}")
    print("Remove it again with:")
    print(f"  python3 scripts/tamper_demo.py --remove --run {source.name}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
