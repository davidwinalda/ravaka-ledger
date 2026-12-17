"""Receipts: verifiable pointers into the ledger.

A receipt looks like ``E000042`` (a whole event) or ``E000042:L10-L14``
(lines 10 to 14 of that event, 1-based, inclusive). An answer whose receipts
do not resolve is rejected: every claim must point at something that was
actually read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .events import Ledger

RECEIPT_RE = re.compile(r"^(E\d{6})(?::L(\d+)(?:-L?(\d+))?)?$")


@dataclass(frozen=True)
class Receipt:
    event_id: str
    start: int | None = None
    end: int | None = None
    raw: str = ""

    def __str__(self) -> str:
        if self.start is None:
            return self.event_id
        if self.end is None or self.end == self.start:
            return f"{self.event_id}:L{self.start}"
        return f"{self.event_id}:L{self.start}-L{self.end}"


@dataclass
class ReceiptCheck:
    receipt: Receipt
    ok: bool
    reason: str = ""
    excerpt: str = ""
    meta: dict = field(default_factory=dict)


def parse_receipt(text: str) -> Receipt | None:
    if not isinstance(text, str):
        return None
    match = RECEIPT_RE.match(text.strip())
    if not match:
        return None
    event_id, start, end = match.groups()
    if start is not None:
        start_i = int(start)
        end_i = int(end) if end is not None else start_i
        if end_i < start_i:
            return None
        return Receipt(event_id=event_id, start=start_i, end=end_i, raw=text.strip())
    return Receipt(event_id=event_id, raw=text.strip())


def validate_receipt(receipt: Receipt, ledger: Ledger, excerpt_chars: int = 400) -> ReceiptCheck:
    event = ledger.get(receipt.event_id)
    if event is None:
        return ReceiptCheck(receipt, False, f"unknown event {receipt.event_id}")

    lines = event.lines
    if receipt.start is None:
        excerpt = "\n".join(lines)[:excerpt_chars]
        return ReceiptCheck(
            receipt,
            True,
            excerpt=excerpt,
            meta={"kind": event.kind, "source": event.source, "line_count": len(lines)},
        )

    if receipt.start < 1 or receipt.end is None or receipt.end > len(lines):
        return ReceiptCheck(
            receipt,
            False,
            f"{receipt.event_id} has {len(lines)} lines; requested {receipt.start}-{receipt.end}",
            meta={"kind": event.kind, "source": event.source, "line_count": len(lines)},
        )

    excerpt = "\n".join(lines[receipt.start - 1 : receipt.end])
    return ReceiptCheck(
        receipt,
        True,
        excerpt=excerpt[:excerpt_chars],
        meta={"kind": event.kind, "source": event.source, "line_count": len(lines)},
    )


def validate_receipts(
    raw_receipts: list[str], ledger: Ledger, excerpt_chars: int = 400
) -> list[ReceiptCheck]:
    checks: list[ReceiptCheck] = []
    for raw in raw_receipts or []:
        receipt = parse_receipt(raw)
        if receipt is None:
            checks.append(ReceiptCheck(Receipt("", raw=raw), False, f"malformed receipt {raw!r}"))
        else:
            checks.append(validate_receipt(receipt, ledger, excerpt_chars=excerpt_chars))
    return checks


def unresolved(checks: list[ReceiptCheck]) -> list[ReceiptCheck]:
    return [check for check in checks if not check.ok]
