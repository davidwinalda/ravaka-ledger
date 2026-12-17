"""The demo: a long-context billing session, then a recall audit.

Runs against a copy of ``demo/workspace`` inside ``runs/`` so the checked-in
fixture is never modified. ``--live`` uses the real SubQ API; the default uses
a scripted mock so the harness runs offline.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .agent import Agent, AgentConfig
from .context import estimate_tokens, to_messages
from .eval import RecallQuestion, format_markdown, run_recall
from .events import Ledger
from .savant import MockSavant, Savant
from .tools import SKIP_DIRS, Workspace

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORKSPACE = REPO_ROOT / "demo" / "workspace"
DEFAULT_RUNS = REPO_ROOT / "runs"

# The ledger is never trimmed, so this budget is the model's context window,
# not a retrieval cap. Savant accepts 4M tokens; leave headroom for the answer
# and the tool schemas. The old 400k default rejected any ledger above ~180k
# tokens, which is exactly the regime this project is about.
CONTEXT_BUDGET = 3_600_000

GOAL = (
    "The billing test suite is failing. Investigate the workspace, find the "
    "cause, fix it, and prove the fix by running the tests. Do not change the "
    "tests."
)


def _event_with(ledger: Ledger, needle: str, nth: int = 0) -> str | None:
    hits = [event for event in ledger.events() if needle in event.content]
    return hits[nth].id if len(hits) > nth else None


def _tool_result_with(ledger: Ledger, needle: str, nth: int = 0) -> str | None:
    hits = [
        event
        for event in ledger.events()
        if event.kind == "tool_result" and needle in event.content
    ]
    return hits[nth].id if len(hits) > nth else None


def generate_archive(root: Path, rows: int) -> None:
    """Write a large deterministic order archive into the run workspace.

    Row ``rows // 2`` carries the unique maximum discount, so a question about
    it can only be answered by reading the whole archive, not by top-k retrieval.
    """
    path = root / "data" / "archive.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    special = max(1, rows // 2)
    lines = ["order_id,customer,qty,unit_price,discount"]
    for index in range(1, rows + 1):
        if index == special:
            lines.append("ORD-7777,Special Customer,7,123.45,999.99")
        else:
            lines.append(
                f"ARC-{index:05d},Customer {index % 97:02d},"
                f"{(index % 5) + 1},{(index * 37 % 5000) / 100:.2f},{(index % 7) * 0.5:.2f}"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def snapshot(ledger: Ledger, workspace: Workspace) -> None:
    ledger.append(
        "observation",
        "workspace",
        "Workspace snapshot: every text file is loaded into the ledger, verbatim, "
        "before the agent starts.",
        meta={"kind": "snapshot"},
    )
    listing = workspace.list_files(".")
    ledger.append(
        "observation",
        "workspace",
        listing.output,
        meta={"kind": "file_tree", "files": listing.meta.get("files", 0)},
    )
    for path in sorted(workspace.root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(workspace.root)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        ledger.append(
            "observation",
            "workspace",
            text,
            meta={"path": str(relative), "lines": len(text.splitlines())},
        )


def _call(call_id: str, name: str, args: dict) -> dict:
    return {
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": json.dumps(args, ensure_ascii=False),
                },
            }
        ]
    }


def build_mock_script(ledger: Ledger, workspace: Workspace) -> list:
    def read_invoice(messages, tools):
        return _call(
            "call_read_invoice",
            "read_file",
            {"path": "app/invoice.py", "start_line": None, "end_line": None},
        )

    def read_test(messages, tools):
        return _call(
            "call_read_test",
            "read_file",
            {"path": "tests/test_invoice.py", "start_line": None, "end_line": None},
        )

    def run_tests_before(messages, tools):
        return _call(
            "call_tests_before",
            "shell",
            {"command": "python3 -m unittest discover -s tests -v", "timeout_s": 60},
        )

    def fix(messages, tools):
        path = workspace.root / "app/invoice.py"
        original = path.read_text(encoding="utf-8")
        fixed = original.replace(
            "return round(subtotal * (1 + TAX_RATE) - discount, 2)",
            "return round((subtotal - discount) * (1 + TAX_RATE), 2)",
        )
        if fixed == original:
            raise AssertionError("the demo bug is no longer where the script expects it")
        return _call(
            "call_write_fix",
            "write_file",
            {"path": "app/invoice.py", "content": fixed},
        )

    def run_tests_after(messages, tools):
        return _call(
            "call_tests_after",
            "shell",
            {"command": "python3 -m unittest discover -s tests -v", "timeout_s": 60},
        )

    def finish(messages, tools):
        receipts = [
            _event_with(ledger, "RETRY_WINDOW = 37"),
            _event_with(ledger, "test_discount_is_applied_before_tax"),
            _tool_result_with(ledger, "[exit code: 1]"),
            _tool_result_with(ledger, "[exit code: 0]"),
        ]
        return _call(
            "call_finish",
            "finish",
            {
                "summary": (
                    "The failing test expects 99.9 for a 100.0 line with a 10.0 discount. "
                    "invoice_total applied tax to the subtotal before subtracting the "
                    "discount; I changed it to discount first, then tax. The suite passes."
                ),
                "receipts": [receipt for receipt in receipts if receipt],
            },
        )

    return [read_invoice, read_test, run_tests_before, fix, run_tests_after, finish]


def build_questions(ledger: Ledger, with_archive: bool = False) -> list[RecallQuestion]:
    config = _event_with(ledger, "RETRY_WINDOW = 37")
    test = _event_with(ledger, "test_discount_is_applied_before_tax")
    orders = _event_with(ledger, "ORD-0042")
    archive = _event_with(ledger, "ORD-7777")
    first_shell = _tool_result_with(ledger, "unittest", 0)
    first_shell_event = next(
        (
            event
            for event in ledger.events()
            if event.kind == "tool_result" and event.meta.get("name") == "shell"
        ),
        None,
    )
    first_command = (first_shell_event.meta.get("command") or "") if first_shell_event else ""
    second_shell = _tool_result_with(ledger, "unittest", 1)
    pass_run = _tool_result_with(ledger, "[exit code: 0]")
    write = _event_with(ledger, "wrote")

    def events(*ids: str | None) -> tuple[str, ...]:
        return tuple(item for item in ids if item)

    questions = [
        RecallQuestion(
            "retry-window",
            "What is RETRY_WINDOW set to in app/config.py?",
            (("37",),),
            events(config),
        ),
        RecallQuestion(
            "test-expectation",
            "What total does the failing test expect for one line with price 100 "
            "and discount 10?",
            (("99.9",),),
            events(test),
        ),
        RecallQuestion(
            "order-id",
            "Which order id has quantity 3 at unit price 19.99?",
            (("ORD-0042",),),
            events(orders),
        ),
        RecallQuestion(
            "first-command",
            "What was the first shell command you ran?",
            ((first_command, first_command[:30]),) if first_command else (("unittest discover",),),
            events(first_shell_event.id if first_shell_event else None),
        ),
        RecallQuestion(
            "bug",
            "Which function did you change in app/invoice.py, and why?",
            (("invoice_total",), ("discount",), ("tax",)),
            events(write),
        ),
        RecallQuestion(
            "test-runs",
            "How many times did you run the test suite in this session?",
            (("2", "twice", "two"),),
            events(first_shell, second_shell),
        ),
        RecallQuestion(
            "post-rewrite-exit",
            "What was the exit code of the test run immediately after the rewrite?",
            (("0",),),
            events(pass_run),
        ),
        RecallQuestion(
            "currency",
            "What is the CURRENCY setting, and which file defines it?",
            (("IDR",), ("config",)),
            events(config),
        ),
    ]
    if with_archive:
        questions.append(
            RecallQuestion(
                "archive-max-discount",
                "In data/archive.csv, which order has the largest discount, and "
                "what is the discount?",
                (("ORD-7777",), ("999.99",)),
                events(archive),
            )
        )
    return questions


def build_mock_recall(ledger: Ledger, questions: list[RecallQuestion]):
    correct = {
        "retry-window": ("RETRY_WINDOW is 37 seconds.", ["RETRY_WINDOW = 37"]),
        "test-expectation": ("99.9.", ["test_discount_is_applied_before_tax"]),
        "order-id": ("ORD-0042.", ["ORD-0042"]),
        "first-command": (
            "python3 -m unittest discover -s tests -v",
            ["$ python3 -m unittest"],
        ),
        "bug": (
            "invoice_total: it applied tax before the discount; I changed it to "
            "apply the discount first.",
            ["def invoice_total", "wrote"],
        ),
        "test-runs": ("Twice.", ["$ python3 -m unittest"]),
        "post-rewrite-exit": ("0.", ["[exit code: 0]"]),
        "currency": ('IDR, defined in app/config.py.', ['CURRENCY = "IDR"']),
        "archive-max-discount": (
            "ORD-7777, with a discount of 999.99.",
            ["ORD-7777"],
        ),
    }

    def reply(messages, tools):
        system = str(messages[0].get("content", ""))
        prompt = str(messages[-1].get("content", ""))
        if "excerpts below" in system:
            mode = "rag"
        elif "recent window" in system:
            mode = "recent"
        else:
            mode = "full"
        question_id = next((q.id for q in questions if q.question in prompt), None)
        if mode != "full" or question_id not in correct:
            data = {
                "answer": "not found in the provided context",
                "receipts": [],
                "confidence": 0.2,
            }
        else:
            answer, needles = correct[question_id]
            receipts = [_event_with(ledger, needle) for needle in needles]
            data = {
                "answer": answer,
                "receipts": [item for item in receipts if item],
                "confidence": 0.9,
            }
        return {"content": json.dumps(data)}

    return reply


def _serialize_check(check) -> dict:
    return {
        "raw": check.receipt.raw,
        "event_id": check.receipt.event_id,
        "start": check.receipt.start,
        "end": check.receipt.end,
        "ok": check.ok,
        "reason": check.reason,
        "excerpt": check.excerpt,
        "meta": check.meta,
    }


def _serialize_answer(result) -> dict:
    return {
        "question_id": result.question_id,
        "mode": result.mode,
        "answer": result.answer,
        "score": result.score,
        "receipts": result.receipts,
        "checks": [_serialize_check(check) for check in result.checks],
        "citation_hit": result.citation_hit,
        "prompt_tokens": result.prompt_tokens,
        "cached_tokens": result.cached_tokens,
        "completion_tokens": result.completion_tokens,
        "error": result.error,
    }


def run_demo(
    live: bool = False,
    runs_dir: str | Path | None = None,
    max_steps: int = 24,
    use_rag: bool = True,
    workspace_dir: str | Path | None = None,
    scale: int = 0,
    verbose: bool = True,
) -> dict:
    runs = Path(runs_dir) if runs_dir else DEFAULT_RUNS
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = runs / stamp
    suffix = 1
    while run_dir.exists():
        suffix += 1
        run_dir = runs / f"{stamp}-{suffix}"
    run_dir.mkdir(parents=True)

    source = Path(workspace_dir) if workspace_dir else DEFAULT_WORKSPACE
    workspace_root = run_dir / "workspace"
    shutil.copytree(source, workspace_root)
    if scale:
        generate_archive(workspace_root, scale)

    ledger = Ledger.create(run_dir / "ledger.jsonl", session_id=f"demo-{stamp}")
    workspace = Workspace(workspace_root)
    snapshot(ledger, workspace)

    if live:
        savant = Savant(session_id=ledger.session_id, reasoning_effort="high")
    else:
        savant = MockSavant(build_mock_script(ledger, workspace), session_id=ledger.session_id)

    report = (lambda line: print(line, flush=True)) if verbose else None
    agent = Agent(
        ledger,
        savant,
        workspace,
        AgentConfig(max_steps=max_steps, max_context_tokens=CONTEXT_BUDGET),
        progress=report,
    )
    outcome = agent.run(GOAL, max_steps=max_steps)

    questions = build_questions(ledger, with_archive=bool(scale))
    if live:
        recall_savant = Savant(session_id=ledger.session_id)
    else:
        recall_savant = MockSavant(build_mock_recall(ledger, questions))

    modes = ("full", "rag", "recent") if use_rag else ("full",)
    recall_results = run_recall(
        ledger,
        recall_savant,
        questions,
        modes=modes,
        max_context_tokens=CONTEXT_BUDGET,
        progress=report,
    )

    return _write_report(
        run_dir,
        stamp,
        live,
        ledger,
        outcome,
        questions,
        recall_results,
        verbose,
        resumed=False,
    )


def _write_report(
    run_dir: Path,
    stamp: str,
    live: bool,
    ledger: Ledger,
    outcome,
    questions,
    recall_results,
    verbose: bool,
    resumed: bool = False,
) -> dict:
    stats = ledger.stats()
    lines = [
        "# Ravaka Ledger demo",
        "",
        f"- Ledger: `{ledger.path.relative_to(REPO_ROOT) if ledger.path.is_relative_to(REPO_ROOT) else ledger.path}`",
        f"- Mode: {'live SubQ Savant' if live else 'mock (scripted model replies)'}",
        *(
            [f"- Resumed: this session stopped and continued from its own ledger ({stats['events']:,} events)"]
            if resumed
            else []
        ),
        f"- Events: {stats['events']:,}",
        f"- Approx. ledger tokens: {stats['approx_tokens']:,}",
        f"- Finished: {outcome.finished}",
        f"- Steps: {outcome.steps}",
        f"- Summary: {outcome.summary}",
        "",
        "## Finish receipts",
        "",
        "| Receipt | Resolves | Excerpt |",
        "|---|---|---|",
    ]
    for check in outcome.checks:
        excerpt = check.excerpt.replace("\n", " ")[:90]
        lines.append(f"| `{check.receipt}` | {'yes' if check.ok else 'no'} | {excerpt} |")
    lines += [""]

    usage_rows = [
        event.meta.get("usage") or {}
        for event in ledger.events()
        if event.kind == "assistant"
    ]
    prompt_tokens = sum(int(row.get("prompt_tokens") or 0) for row in usage_rows)
    completion_tokens = sum(int(row.get("completion_tokens") or 0) for row in usage_rows)
    cached_tokens = sum(
        int((row.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        for row in usage_rows
    )
    cache_rate = cached_tokens / prompt_tokens if prompt_tokens else 0.0
    events = list(ledger.events())
    request_sizes = [
        estimate_tokens(to_messages(events[:index]))
        for index, event in enumerate(events)
        if event.kind == "assistant"
    ]
    lines += [
        "## Agent usage",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Model turns | {len(usage_rows)} |",
        f"| Prompt tokens | {prompt_tokens:,} |",
        f"| Cached prompt tokens | {cached_tokens:,} ({cache_rate:.0%}) |",
        f"| Completion tokens (incl. reasoning) | {completion_tokens:,} |",
        f"| First request (approx.) | {request_sizes[0]:,} tokens |" if request_sizes else "| First request (approx.) | n/a |",
        f"| Peak request (approx.) | {max(request_sizes):,} tokens |" if request_sizes else "| Peak request (approx.) | n/a |",
        "",
    ]
    if not live:
        lines += [
            "> Mock run: replies are scripted so the harness runs without an API key.",
            "> Rerun with `--live` (and `SUBQ_API_KEY`) for real Savant answers.",
            "",
        ]
    lines.append(format_markdown(recall_results, questions))

    report = "\n".join(lines)
    (run_dir / "report.md").write_text(report, encoding="utf-8")
    (run_dir / "results.json").write_text(
        json.dumps(
            {
                "run_id": run_dir.name,
                "created_at": stamp,
                "live": live,
                "resumed": resumed,
                "ledger": str(ledger.path),
                "stats": stats,
                "agent": {
                    "finished": outcome.finished,
                    "summary": outcome.summary,
                    "receipts": outcome.receipts,
                    "checks": [_serialize_check(check) for check in outcome.checks],
                    "steps": outcome.steps,
                },
                "questions": [
                    {
                        "id": question.id,
                        "question": question.question,
                        "expect": [list(group) for group in question.expect],
                        "expected_events": list(question.expected_events),
                    }
                    for question in questions
                ],
                "recall": [_serialize_answer(result) for result in recall_results],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    if verbose:
        print(report)

    return {
        "run_dir": run_dir,
        "ledger": ledger,
        "outcome": outcome,
        "questions": questions,
        "recall": recall_results,
        "report_path": run_dir / "report.md",
    }


def resume_demo(
    run_id: str,
    runs_dir: str | Path | None = None,
    max_steps: int = 24,
    use_rag: bool = True,
    verbose: bool = True,
    progress: bool = True,
) -> dict:
    """Continue a session that stopped: crash, rate limit, or killed process.

    There is no checkpoint to load. The ledger file and the workspace on disk
    are the entire state of the agent, so opening them *is* the resume: the
    next request re-reads every event that was written before the stop.
    """
    runs = Path(runs_dir) if runs_dir else DEFAULT_RUNS
    run_dir = runs / run_id
    ledger_path = run_dir / "ledger.jsonl"
    if not ledger_path.exists():
        raise FileNotFoundError(f"no ledger at {ledger_path}")

    ledger = Ledger(ledger_path)
    workspace = Workspace(run_dir / "workspace")
    report = lambda line: print(line, flush=True) if progress else None  # noqa: E731
    started_at = len(ledger)
    if progress:
        tokens = ledger.stats()["approx_tokens"]
        print(
            f"resuming {run_id}: {started_at} events, ~{tokens:,} tokens on disk",
            flush=True,
        )

    savant = Savant(session_id=ledger.session_id, reasoning_effort="high")
    agent = Agent(
        ledger,
        savant,
        workspace,
        AgentConfig(max_steps=max_steps, max_context_tokens=CONTEXT_BUDGET),
        progress=report,
    )
    outcome = agent.run(GOAL, max_steps=max_steps)

    archive = (run_dir / "workspace" / "data" / "archive.csv").exists()
    questions = build_questions(ledger, with_archive=archive)
    recall_savant = Savant(session_id=ledger.session_id, reasoning_effort=None)
    modes = ("full", "rag", "recent") if use_rag else ("full",)
    recall_results = run_recall(
        ledger,
        recall_savant,
        questions,
        modes=modes,
        max_context_tokens=CONTEXT_BUDGET,
        progress=report,
    )

    stamp = run_id.split("-")[0]
    return _write_report(
        run_dir,
        stamp,
        True,
        ledger,
        outcome,
        questions,
        recall_results,
        verbose,
        resumed=started_at > 0,
    )
