"""Recall evaluation: full-ledger replay versus short-context baselines.

Questions are answered from the ledger in three modes:

- ``full``   the complete ledger, in one request
- ``rag``    BM25 retrieval over ledger chunks, top-k only
- ``recent`` only the most recent slice of history

Every answer must be JSON with receipts. Receipts are checked against the
ledger, so an answer can be right and still fail the audit.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .context import check_budget, to_messages
from .events import Ledger
from .rag import BM25, Chunk, chunk_events, rag_messages, recent_window_messages
from .receipts import ReceiptCheck, validate_receipts

RECALL_SYSTEM = """\
You answer questions about a long recorded session. You may be given the whole \
session or only a slice of it. Answer only from the material provided, in JSON:
- "answer": a short, direct answer.
- "receipts": ledger pointers like E000042 or E000042:L10-L14 that prove it.
- "confidence": 0 to 1.

If the material does not contain the answer, say "not found in the provided \
context" and return an empty receipts list. Never guess.
"""

RECALL_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "recall_answer",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "receipts": {"type": "array", "items": {"type": "string"}},
                "confidence": {"type": "number"},
            },
            "required": ["answer", "receipts", "confidence"],
            "additionalProperties": False,
        },
    },
}

NUMBER_RE = re.compile(r"(?<!\w)(\d+(?:\.\d+)?)(?!\w)")


def normalize(text: str) -> str:
    text = (text or "").lower().replace(",", "")

    def trim(match: re.Match) -> str:
        value = match.group(1)
        if "." in value:
            value = value.rstrip("0").rstrip(".")
        return value

    text = NUMBER_RE.sub(trim, text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class RecallQuestion:
    id: str
    question: str
    # Each group is satisfied if any alternative appears in the answer.
    expect: tuple[tuple[str, ...], ...]
    # Event ids whose presence in the receipts would count as a citation hit.
    expected_events: tuple[str, ...] = ()

    def score(self, answer: str) -> float:
        if not self.expect:
            return 1.0 if answer.strip() else 0.0
        text = normalize(answer)
        hits = sum(
            1 for group in self.expect if any(normalize(alt) in text for alt in group)
        )
        return hits / len(self.expect)


@dataclass
class RecallAnswer:
    question_id: str
    mode: str
    answer: str = ""
    score: float = 0.0
    receipts: list[str] = field(default_factory=list)
    checks: list[ReceiptCheck] = field(default_factory=list)
    citation_hit: bool = False
    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    error: str = ""

    @property
    def receipts_ok(self) -> int:
        return sum(1 for check in self.checks if check.ok)

    @property
    def receipts_total(self) -> int:
        return len(self.checks)


def parse_json_content(content: str | None) -> dict:
    if not content:
        raise ValueError("empty model response")
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _record(question: RecallQuestion, mode: str, reply) -> RecallAnswer:
    data = parse_json_content(reply.content)
    answer = str(data.get("answer", ""))
    receipts = [str(item) for item in (data.get("receipts") or [])]
    return RecallAnswer(
        question_id=question.id,
        mode=mode,
        answer=answer,
        score=question.score(answer),
        receipts=receipts,
        checks=[],  # filled by the caller, which has the ledger
        prompt_tokens=reply.prompt_tokens,
        cached_tokens=reply.cached_tokens,
        completion_tokens=reply.completion_tokens,
    )


def run_recall(
    ledger: Ledger,
    savant,
    questions: list[RecallQuestion],
    modes: tuple[str, ...] = ("full", "rag", "recent"),
    rag_k: int = 8,
    max_context_tokens: int = 400_000,
    recent_tokens: int = 120_000,
    max_tokens: int = 8192,
    progress=None,
) -> list[RecallAnswer]:
    events = list(ledger.events())
    chunks: list[Chunk] = chunk_events(events)
    index = BM25(chunks)
    results: list[RecallAnswer] = []
    total = len(questions) * len(modes)
    done = 0

    for question in questions:
        for mode in modes:
            done += 1
            if progress:
                progress(f"[recall {done}/{total}] {question.id} · {mode}")
            try:
                if mode == "full":
                    messages = (
                        [{"role": "system", "content": RECALL_SYSTEM}]
                        + to_messages(events)
                        + [{"role": "user", "content": question.question}]
                    )
                    check_budget(messages, max_context_tokens)
                elif mode == "rag":
                    hits = index.search(question.question, k=rag_k)
                    messages = rag_messages(question.question, [chunk for _, chunk in hits])
                elif mode == "recent":
                    messages = recent_window_messages(question.question, events, recent_tokens)
                else:
                    raise ValueError(f"unknown mode {mode}")

                reply = savant.chat(
                    messages,
                    response_format=RECALL_FORMAT,
                    reasoning_effort="high",
                    max_tokens=max_tokens,
                )
                result = _record(question, mode, reply)
                result.checks = validate_receipts(result.receipts, ledger)
                result.citation_hit = any(
                    check.ok and check.receipt.event_id in question.expected_events
                    for check in result.checks
                )
                results.append(result)
            except Exception as exc:  # keep one failure from killing the run
                results.append(
                    RecallAnswer(
                        question_id=question.id,
                        mode=mode,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
    return results


def summarize(results: list[ReceiptCheck | RecallAnswer]) -> dict[str, dict]:
    modes: dict[str, dict] = {}
    for result in results:
        if not isinstance(result, RecallAnswer):
            continue
        stats = modes.setdefault(
            result.mode,
            {
                "answers": 0,
                "errors": 0,
                "score_sum": 0.0,
                "receipts_ok": 0,
                "receipts_total": 0,
                "citation_hits": 0,
                "prompt_tokens": 0,
                "cached_tokens": 0,
            },
        )
        stats["answers"] += 1
        stats["score_sum"] += result.score
        stats["receipts_ok"] += result.receipts_ok
        stats["receipts_total"] += result.receipts_total
        stats["citation_hits"] += 1 if result.citation_hit else 0
        stats["prompt_tokens"] += result.prompt_tokens
        stats["cached_tokens"] += result.cached_tokens
        if result.error:
            stats["errors"] += 1
    for stats in modes.values():
        count = stats["answers"] or 1
        stats["accuracy"] = stats["score_sum"] / count
        stats["receipt_validity"] = (
            stats["receipts_ok"] / stats["receipts_total"] if stats["receipts_total"] else 0.0
        )
        stats["avg_prompt_tokens"] = stats["prompt_tokens"] // count
        stats["cache_hit_rate"] = (
            stats["cached_tokens"] / stats["prompt_tokens"] if stats["prompt_tokens"] else 0.0
        )
    return modes


def format_markdown(results: list[RecallAnswer], questions: list[RecallQuestion]) -> str:
    by_id = {question.id: question for question in questions}
    stats = summarize(results)

    lines = ["## Recall: full ledger vs short-context baselines", ""]
    lines.append("| Mode | Answers | Avg score | Receipt validity | Citation hit | Avg prompt tokens | Cache hit rate |")
    lines.append("|---|---|---|---|---|---|---|")
    for mode, row in stats.items():
        lines.append(
            f"| `{mode}` | {row['answers']} | {row['accuracy']:.2f} | "
            f"{row['receipt_validity']:.2f} | {row['citation_hits']} | "
            f"{row['avg_prompt_tokens']:,} | {row['cache_hit_rate']:.0%} |"
        )

    lines += ["", "| Question | Full | RAG | Recent |", "|---|---|---|---|"]
    per_question: dict[str, dict[str, str]] = {}
    for result in results:
        question = by_id.get(result.question_id)
        label = question.question if question else result.question_id
        cell = f"{result.score:.1f} ({result.receipts_ok}/{result.receipts_total} receipts)"
        if result.error:
            cell = f"error: {result.error[:60]}"
        per_question.setdefault(label, {})[result.mode] = cell
    for label, modes in per_question.items():
        lines.append(
            f"| {label} | {modes.get('full', '')} | {modes.get('rag', '')} | {modes.get('recent', '')} |"
        )
    return "\n".join(lines) + "\n"
