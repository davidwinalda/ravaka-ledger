"""Stdlib-only MCP (Model Context Protocol) server for a Ravaka Ledger.

Coding agents such as Goose, Pi and OpenCode speak MCP over stdin/stdout.
Running this module starts a local helper process (no port, no daemon) that
exposes the ledger as four tools plus a readable resource:

    ledger_append   append an event, return its id and receipt
    ledger_read     read the ledger verbatim, with 1-based line numbers
    ledger_verify   re-read the file and check every hash in the chain
    ledger_receipt  resolve a receipt such as E000042:L10-L14
    ledger://current  the whole ledger as one readable text resource

The transport is JSON-RPC 2.0, one JSON object per line on stdin/stdout.
Logs go to stderr only, so stdout carries protocol messages and nothing else.

    python3 -m ravaka_ledger.mcp --ledger .ravaka/ledger.jsonl

This is cooperative memory for coding agents: the model decides when to call
the tools. It does not replace the agent's own context window.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, TextIO

from . import __version__
from .events import GENESIS_HASH, Event, Ledger, LedgerError
from .receipts import parse_receipt, validate_receipt

try:  # POSIX advisory locks keep two agents sharing one ledger file safe
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback is single-writer
    fcntl = None  # type: ignore[assignment]

SERVER_NAME = "ravaka-ledger"
DEFAULT_LEDGER_PATH = ".ravaka/ledger.jsonl"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
LATEST_PROTOCOL_VERSION = SUPPORTED_PROTOCOL_VERSIONS[0]

SERVER_INSTRUCTIONS = """\
Ravaka Ledger is an append-only, hash-chained memory ledger.
Use ledger_read to see the complete history verbatim (oldest to newest), or a
range of events. Every event has an id like E000042 and numbered lines
L1, L2, ...; cite a fact as [E000042] or [E000042:L10-L14].
Use ledger_append to record a user message, an assistant reply, a tool call or
a tool result; it returns the new event id and hash.
Use ledger_receipt to check that a citation resolves, and ledger_verify to
prove the hash chain is intact. Never edit the ledger file directly.
"""

TOOLS: list[dict[str, Any]] = [
    {
        "name": "ledger_append",
        "description": (
            "Append one immutable event to the Ravaka Ledger. Returns the new "
            "event id (like E000042), its hash and a receipt you can cite. "
            "Use kind=user for user messages, kind=assistant for replies, "
            "kind=tool_result for tool output, and kind=observation or note "
            "for other facts worth remembering."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "description": (
                        "Event kind, e.g. user, assistant, tool_call, "
                        "tool_result, observation, note, screen, system."
                    ),
                },
                "content": {
                    "type": "string",
                    "description": "Verbatim event content to store.",
                },
                "source": {
                    "type": "string",
                    "description": (
                        "Who produced the event, e.g. user, agent, goose, pi, "
                        "opencode, tool:shell."
                    ),
                    "default": "agent",
                },
                "meta": {
                    "type": "object",
                    "description": "Optional structured metadata (e.g. tool name, exit code).",
                    "additionalProperties": True,
                },
            },
            "required": ["kind", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ledger_read",
        "description": (
            "Read the ledger verbatim, oldest to newest, with line numbers "
            "L1, L2, ... so you can cite receipts like E000042:L10-L14. With "
            "no arguments returns the complete ledger. Use start_event and "
            "end_event (event sequence numbers) to read a slice."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_event": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "First event sequence number to include (1-based).",
                },
                "end_event": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Last event sequence number to include (inclusive).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ledger_verify",
        "description": (
            "Re-read the ledger from disk and recompute every hash. Returns "
            "ok=true only when the whole hash chain is intact; otherwise names "
            "the first event that no longer matches."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "ledger_receipt",
        "description": (
            "Resolve a receipt like E000042 or E000042:L10-L14 against the "
            "ledger. Returns the exact excerpt and whether the receipt is valid."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "receipt": {
                    "type": "string",
                    "description": "Receipt to resolve, e.g. E000042 or E000042:L10-L14.",
                },
            },
            "required": ["receipt"],
            "additionalProperties": False,
        },
    },
]

RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "ledger://current",
        "name": "Ravaka Ledger",
        "description": "The complete ledger as readable numbered text.",
        "mimeType": "text/plain",
    }
]

RESOURCE_TEMPLATES: list[dict[str, Any]] = [
    {
        "uriTemplate": "ledger://event/{event_id}",
        "name": "Ravaka Ledger event",
        "description": "One ledger event by id, e.g. ledger://event/E000001.",
        "mimeType": "text/plain",
    }
]


def format_event(event: Event) -> str:
    """Render one event with 1-based line numbers matching receipt syntax."""
    header = (
        f"[{event.id}] {event.ts} kind={event.kind} source={event.source} "
        f"lines={event.line_count} hash={event.hash[:12]}"
    )
    body = [f"L{index}: {line}" for index, line in enumerate(event.lines, 1)]
    return "\n".join([header, *body])


def format_read(
    ledger: Ledger,
    start_event: int | None = None,
    end_event: int | None = None,
) -> str:
    events = ledger.events()
    selected = [
        event
        for event in events
        if (start_event is None or event.seq >= start_event)
        and (end_event is None or event.seq <= end_event)
    ]
    lines = [
        f"Ravaka Ledger — session {ledger.session_id} — {len(events)} event(s)",
    ]
    if not events:
        lines.append("The ledger is empty. Call ledger_append to record an event.")
        return "\n".join(lines) + "\n"
    if selected:
        lines.append(
            f"showing {selected[0].id}–{selected[-1].id} "
            f"({len(selected)} of {len(events)} event(s)), hash chain intact"
        )
    else:
        lines.append(
            f"no events in the requested range (ledger has "
            f"{events[0].id}–{events[-1].id})"
        )
    lines.append(
        "Cite as [E000001] for a whole event or [E000001:L2-L4] for lines "
        "(1-based, inclusive)."
    )
    lines.append("")
    for event in selected:
        lines.append(format_event(event))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


class LedgerStore:
    """File-backed ledger access that reloads on every call.

    Two agents (say Goose and Pi) may point at the same ledger file from
    separate processes. Reloading before every operation plus an advisory
    file lock keeps appends serialised and extending the same hash chain.
    """

    def __init__(self, path: str | Path, session_id: str | None = None):
        self.path = Path(path).expanduser()
        self.session_id = session_id
        self.lock_path = self.path.with_name(self.path.name + ".lock")

    @contextmanager
    def _locked(self) -> Iterator[None]:
        if fcntl is None:
            yield
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _fresh(self) -> Ledger:
        ledger = Ledger(self.path, session_id=self.session_id)
        return ledger

    def _new(self) -> Ledger:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        session = (
            self.session_id
            or os.environ.get("RAVAKA_SESSION_ID")
            or self.path.parent.name
            or "mcp"
        )
        return Ledger.create(self.path, session_id=session)

    def append(
        self,
        kind: str,
        content: str,
        source: str = "agent",
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._locked():
            if self.path.exists():
                ledger = self._fresh()
            else:
                ledger = self._new()
            event = ledger.append(kind, source, content, meta=meta or {})
            return {
                "ok": True,
                "event_id": event.id,
                "seq": event.seq,
                "ts": event.ts,
                "kind": event.kind,
                "source": event.source,
                "lines": event.line_count,
                "hash": event.hash,
                "prev_hash": event.prev_hash,
                "receipt": event.id,
                "hint": f"Cite as [{event.id}] or [{event.id}:L1-L{event.line_count}].",
            }

    def read(
        self,
        start_event: int | None = None,
        end_event: int | None = None,
    ) -> str:
        with self._locked():
            if not self.path.exists():
                lines = [
                    "Ravaka Ledger — session (not created yet) — 0 events",
                    "The ledger is empty. Call ledger_append to record an event.",
                ]
                return "\n".join(lines) + "\n"
            ledger = self._fresh()
            return format_read(ledger, start_event, end_event)

    def verify(self) -> dict[str, Any]:
        with self._locked():
            if not self.path.exists():
                return {
                    "ok": True,
                    "events": 0,
                    "session_id": None,
                    "path": str(self.path),
                    "last_event": None,
                    "last_hash": GENESIS_HASH,
                    "problems": [],
                }
            try:
                ledger = self._fresh()
            except LedgerError as exc:
                return {
                    "ok": False,
                    "events": None,
                    "session_id": None,
                    "path": str(self.path),
                    "last_event": None,
                    "last_hash": None,
                    "problems": [str(exc)],
                }
            last = ledger.last
            return {
                "ok": True,
                "events": len(ledger),
                "session_id": ledger.session_id,
                "path": str(ledger.path),
                "last_event": last.id if last else None,
                "last_hash": last.hash if last else GENESIS_HASH,
                "problems": [],
            }

    def receipt(self, raw: str) -> dict[str, Any]:
        parsed = parse_receipt(raw)
        if parsed is None:
            return {
                "ok": False,
                "receipt": raw,
                "error": "malformed receipt; expected E000042 or E000042:L10-L14",
            }
        with self._locked():
            if not self.path.exists():
                return {
                    "ok": False,
                    "receipt": str(parsed),
                    "error": f"unknown event {parsed.event_id} (ledger is empty)",
                }
            ledger = self._fresh()
            check = validate_receipt(parsed, ledger)
            event = ledger.get(parsed.event_id)
            result: dict[str, Any] = {
                "ok": check.ok,
                "receipt": str(parsed),
                "event_id": parsed.event_id,
                "start_line": parsed.start,
                "end_line": parsed.end if parsed.start is not None else None,
                "excerpt": check.excerpt,
                "kind": check.meta.get("kind"),
                "source": check.meta.get("source"),
                "line_count": check.meta.get("line_count"),
            }
            if event is not None:
                result["ts"] = event.ts
                result["hash"] = event.hash
            if not check.ok:
                result["error"] = check.reason
            return result

    def event_text(self, event_id: str) -> str | None:
        with self._locked():
            if not self.path.exists():
                return None
            ledger = self._fresh()
            event = ledger.get(event_id)
            return format_event(event) if event is not None else None


def _tool_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    if isinstance(payload, str):
        text = payload
    else:
        text = json.dumps(payload, indent=2, ensure_ascii=False)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


class MCPServer:
    """JSON-RPC dispatcher for the MCP methods this server supports."""

    def __init__(self, store: LedgerStore):
        self.store = store

    # ------------------------------------------------------------- protocol
    def handle(self, message: Any) -> dict[str, Any] | None:
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            if isinstance(message, dict) and "id" in message:
                return self._error(message.get("id"), -32600, "Invalid Request")
            return None
        if "id" not in message:
            # Notification (e.g. notifications/initialized): never reply.
            return None
        msg_id = message.get("id")
        method = message.get("method")
        params = message.get("params") or {}
        if not isinstance(method, str):
            return self._error(msg_id, -32600, "Invalid Request: missing method")
        if not isinstance(params, dict):
            return self._error(msg_id, -32602, "Invalid params: expected an object")

        try:
            if method == "initialize":
                return self._ok(msg_id, self._initialize(params))
            if method == "ping":
                return self._ok(msg_id, {})
            if method == "tools/list":
                return self._ok(msg_id, {"tools": TOOLS})
            if method == "tools/call":
                return self._tools_call(msg_id, params)
            if method == "resources/list":
                return self._ok(msg_id, {"resources": RESOURCES})
            if method == "resources/templates/list":
                return self._ok(msg_id, {"resourceTemplates": RESOURCE_TEMPLATES})
            if method == "resources/read":
                return self._resources_read(msg_id, params)
            return self._error(msg_id, -32601, f"Method not found: {method}")
        except json.JSONDecodeError as exc:
            return self._error(msg_id, -32700, f"Parse error: {exc}")
        except Exception as exc:  # keep the server alive; never print to stdout
            print(f"[ravaka-ledger mcp] internal error: {exc!r}", file=sys.stderr)
            return self._error(msg_id, -32603, f"Internal error: {exc}")

    def _ok(self, msg_id: Any, result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def _error(self, msg_id: Any, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": code, "message": message},
        }

    def _initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        requested = params.get("protocolVersion")
        if requested in SUPPORTED_PROTOCOL_VERSIONS:
            version = requested
        else:
            version = LATEST_PROTOCOL_VERSION
        return {
            "protocolVersion": version,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
            },
            "serverInfo": {"name": SERVER_NAME, "version": __version__},
            "instructions": SERVER_INSTRUCTIONS,
        }

    # ---------------------------------------------------------------- tools
    def _tools_call(self, msg_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str):
            return self._error(msg_id, -32602, "Invalid params: missing tool name")
        if not isinstance(arguments, dict):
            return self._error(msg_id, -32602, "Invalid params: arguments must be an object")
        if name not in {tool["name"] for tool in TOOLS}:
            return self._error(msg_id, -32602, f"Unknown tool: {name}")

        try:
            if name == "ledger_append":
                result = self._call_append(arguments)
            elif name == "ledger_read":
                result = self._call_read(arguments)
            elif name == "ledger_verify":
                result = self._call_verify(arguments)
            else:
                result = self._call_receipt(arguments)
        except LedgerError as exc:
            return self._ok(msg_id, _tool_result(f"Ledger error: {exc}", is_error=True))
        return self._ok(msg_id, result)

    def _call_append(self, arguments: dict[str, Any]) -> dict[str, Any]:
        kind = arguments.get("kind")
        content = arguments.get("content")
        source = arguments.get("source", "agent")
        meta = arguments.get("meta", {})
        if not isinstance(kind, str) or not kind.strip():
            return _tool_result("'kind' is required and must be a non-empty string.", is_error=True)
        if not isinstance(content, str):
            return _tool_result("'content' is required and must be a string.", is_error=True)
        if not isinstance(source, str) or not source.strip():
            return _tool_result("'source' must be a non-empty string.", is_error=True)
        if meta is None:
            meta = {}
        if not isinstance(meta, dict):
            return _tool_result("'meta' must be an object.", is_error=True)
        try:
            json.dumps(meta, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            return _tool_result(f"'meta' is not JSON-serialisable: {exc}", is_error=True)
        payload = self.store.append(kind.strip(), content, source=source.strip(), meta=meta)
        return _tool_result(payload)

    def _call_read(self, arguments: dict[str, Any]) -> dict[str, Any]:
        start = arguments.get("start_event")
        end = arguments.get("end_event")
        for label, value in (("start_event", start), ("end_event", end)):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 1
            ):
                return _tool_result(
                    f"'{label}' must be an integer >= 1.", is_error=True
                )
        if start is not None and end is not None and start > end:
            return _tool_result(
                "'start_event' must be <= 'end_event'.", is_error=True
            )
        return _tool_result(self.store.read(start, end))

    def _call_verify(self, arguments: dict[str, Any]) -> dict[str, Any]:
        payload = self.store.verify()
        return _tool_result(payload, is_error=not payload["ok"])

    def _call_receipt(self, arguments: dict[str, Any]) -> dict[str, Any]:
        raw = arguments.get("receipt")
        if not isinstance(raw, str) or not raw.strip():
            return _tool_result("'receipt' is required and must be a string.", is_error=True)
        payload = self.store.receipt(raw.strip())
        return _tool_result(payload, is_error=not payload.get("ok", False))

    # ------------------------------------------------------------ resources
    def _resources_read(self, msg_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        uri = params.get("uri")
        if not isinstance(uri, str):
            return self._error(msg_id, -32602, "Invalid params: missing uri")
        if uri == "ledger://current":
            text = self.store.read()
            return self._ok(
                msg_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "text/plain", "text": text}
                    ]
                },
            )
        prefix = "ledger://event/"
        if uri.startswith(prefix):
            event_id = uri[len(prefix) :]
            text = self.store.event_text(event_id)
            if text is None:
                return self._error(msg_id, -32002, f"Resource not found: {uri}")
            return self._ok(
                msg_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "text/plain", "text": text + "\n"}
                    ]
                },
            )
        return self._error(msg_id, -32002, f"Resource not found: {uri}")


def _write_message(out: TextIO, message: dict[str, Any]) -> None:
    out.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n")
    out.flush()


def serve(server: MCPServer, stdin: TextIO, stdout: TextIO) -> int:
    """Read newline-delimited JSON-RPC from stdin, answer on stdout."""
    for raw in stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            _write_message(
                stdout,
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                },
            )
            continue
        response = server.handle(message)
        if response is not None:
            _write_message(stdout, response)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m ravaka_ledger.mcp",
        description="Serve a Ravaka Ledger to coding agents over MCP (stdio).",
    )
    parser.add_argument(
        "--ledger",
        default=os.environ.get("RAVAKA_LEDGER_PATH", DEFAULT_LEDGER_PATH),
        help=f"ledger file path (default: $RAVAKA_LEDGER_PATH or {DEFAULT_LEDGER_PATH})",
    )
    parser.add_argument(
        "--session-id",
        default=None,
        help="session id used when creating a new ledger (default: parent folder name)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = LedgerStore(args.ledger, session_id=args.session_id)
    # Fail loudly on stderr (never stdout) if an existing ledger is corrupt.
    if store.path.exists():
        try:
            store._fresh()
        except LedgerError as exc:
            print(f"[ravaka-ledger mcp] cannot open ledger: {exc}", file=sys.stderr)
            return 1
    print(
        f"[ravaka-ledger mcp] serving {store.path} on stdio "
        f"(MCP {LATEST_PROTOCOL_VERSION})",
        file=sys.stderr,
    )
    try:
        return serve(MCPServer(store), sys.stdin, sys.stdout)
    except (BrokenPipeError, KeyboardInterrupt):
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
