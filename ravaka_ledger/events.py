"""Append-only, hash-chained event ledger.

Every event is immutable once written. The hash chain makes the history
tamper-evident: changing any past event breaks every hash after it.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

GENESIS_HASH = "0" * 64


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def canonical_json(payload: dict[str, Any]) -> str:
    """Stable JSON encoding, used for hashing and for on-disk storage."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LedgerError(RuntimeError):
    """Raised when a ledger is corrupt, tampered with, or used incorrectly."""


@dataclass(frozen=True)
class Event:
    id: str
    seq: int
    ts: str
    kind: str
    source: str
    content: str
    meta: dict[str, Any] = field(default_factory=dict)
    prev_hash: str = GENESIS_HASH
    hash: str = ""

    @property
    def lines(self) -> list[str]:
        return self.content.splitlines() or [""]

    @property
    def line_count(self) -> int:
        return len(self.lines)

    def body(self) -> dict[str, Any]:
        """Everything the hash covers (the id is derived from seq)."""
        return {
            "seq": self.seq,
            "ts": self.ts,
            "kind": self.kind,
            "source": self.source,
            "content": self.content,
            "meta": self.meta,
        }

    def to_dict(self) -> dict[str, Any]:
        data = self.body()
        data["id"] = self.id
        data["prev_hash"] = self.prev_hash
        data["hash"] = self.hash
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Event":
        return cls(
            id=data["id"],
            seq=data["seq"],
            ts=data["ts"],
            kind=data["kind"],
            source=data["source"],
            content=data["content"],
            meta=data.get("meta") or {},
            prev_hash=data["prev_hash"],
            hash=data["hash"],
        )


class Ledger:
    """A hash-chained, append-only event log persisted as JSONL."""

    def __init__(self, path: str | Path, session_id: str | None = None):
        self.path = Path(path)
        self.meta_path = self.path.with_suffix(".meta.json")
        self._lock = threading.Lock()
        self._events: list[Event] = []
        self._by_id: dict[str, Event] = {}
        self.session_id = session_id or self._load_session_id() or self.path.stem
        if self.path.exists():
            self.reload()

    # ------------------------------------------------------------------ setup
    @classmethod
    def create(cls, path: str | Path, session_id: str | None = None) -> "Ledger":
        path = Path(path)
        if path.exists():
            raise LedgerError(f"ledger already exists: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        ledger = cls(path, session_id=session_id)
        ledger._write_meta()
        return ledger

    def _load_session_id(self) -> str | None:
        if self.meta_path.exists():
            try:
                return json.loads(self.meta_path.read_text(encoding="utf-8")).get("session_id")
            except (json.JSONDecodeError, OSError):
                return None
        return None

    def _write_meta(self) -> None:
        self.meta_path.write_text(
            json.dumps({"session_id": self.session_id}, indent=2) + "\n",
            encoding="utf-8",
        )

    # ------------------------------------------------------------------- read
    def reload(self) -> None:
        events: list[Event] = []
        with self.path.open("r", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise LedgerError(f"{self.path}:{lineno}: invalid JSON ({exc})") from exc
                events.append(Event.from_dict(data))

        prev = GENESIS_HASH
        for expected_seq, event in enumerate(events, 1):
            if event.seq != expected_seq:
                raise LedgerError(
                    f"{self.path}: expected event {expected_seq}, found {event.seq}"
                )
            if event.prev_hash != prev:
                raise LedgerError(f"{self.path}: broken chain at {event.id}")
            if _sha256(prev + canonical_json(event.body())) != event.hash:
                raise LedgerError(f"{self.path}: hash mismatch at {event.id} (tampered?)")
            prev = event.hash

        self._events = events
        self._by_id = {event.id: event for event in events}

    def events(self) -> tuple[Event, ...]:
        return tuple(self._events)

    def get(self, event_id: str) -> Event | None:
        return self._by_id.get(event_id)

    @property
    def last(self) -> Event | None:
        return self._events[-1] if self._events else None

    def __len__(self) -> int:
        return len(self._events)

    def __iter__(self) -> Iterator[Event]:
        return iter(self._events)

    # ------------------------------------------------------------------ write
    def append(
        self,
        kind: str,
        source: str,
        content: str,
        meta: dict[str, Any] | None = None,
    ) -> Event:
        if not isinstance(content, str):
            content = str(content)
        with self._lock:
            seq = len(self._events) + 1
            prev_hash = self._events[-1].hash if self._events else GENESIS_HASH
            body = {
                "seq": seq,
                "ts": utc_now(),
                "kind": kind,
                "source": source,
                "content": content,
                "meta": meta or {},
            }
            digest = _sha256(prev_hash + canonical_json(body))
            event = Event(
                id=f"E{seq:06d}",
                prev_hash=prev_hash,
                hash=digest,
                **body,
            )
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(canonical_json(event.to_dict()) + "\n")
            self._events.append(event)
            self._by_id[event.id] = event
            return event

    # ----------------------------------------------------------------- checks
    def verify(self) -> list[str]:
        """Re-read the file from disk and report every integrity problem."""
        problems: list[str] = []
        try:
            self.reload()
        except LedgerError as exc:
            problems.append(str(exc))
        return problems

    def stats(self) -> dict[str, Any]:
        chars = sum(len(event.content) for event in self._events)
        kinds: dict[str, int] = {}
        for event in self._events:
            kinds[event.kind] = kinds.get(event.kind, 0) + 1
        return {
            "session_id": self.session_id,
            "events": len(self._events),
            "chars": chars,
            "approx_tokens": chars // 4,
            "kinds": kinds,
            "path": str(self.path),
        }
