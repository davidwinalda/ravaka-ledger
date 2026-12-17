"""Tools the agent can use, bound to one workspace directory.

Every path is resolved and checked to stay inside the workspace. Shell
commands run with the workspace as their working directory and a timeout.
Outputs are truncated, never summarized, so the ledger stays lossless within
a known bound.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_TOOL_OUTPUT = 120_000  # characters kept from one tool result
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache"}


class ToolError(RuntimeError):
    pass


@dataclass
class ToolResult:
    output: str
    meta: dict[str, Any] = field(default_factory=dict)
    is_error: bool = False


def _truncate(text: str, limit: int = MAX_TOOL_OUTPUT) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    half = limit // 2
    return (
        text[:half]
        + f"\n\n... [{len(text) - limit} characters truncated] ...\n\n"
        + text[-half:],
        True,
    )


class Workspace:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, path: str) -> Path:
        if path is None:
            path = "."
        candidate = (self.root / path).resolve()
        if candidate != self.root and not candidate.is_relative_to(self.root):
            raise ToolError(f"path escapes the workspace: {path}")
        return candidate

    def execute(self, name: str, args: dict[str, Any]) -> ToolResult:
        if name == "shell":
            return self.shell(args.get("command", ""), args.get("timeout_s"))
        if name == "read_file":
            return self.read_file(args.get("path", ""), args.get("start_line"), args.get("end_line"))
        if name == "write_file":
            return self.write_file(args.get("path", ""), args.get("content", ""))
        if name == "list_files":
            return self.list_files(args.get("path", "."))
        raise ToolError(f"unknown tool: {name}")

    def shell(self, command: str, timeout_s: int | None = None) -> ToolResult:
        timeout = int(timeout_s) if timeout_s else 30
        started = time.time()
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            parts = [f"$ {command}"]
            if proc.stdout:
                parts.append("[stdout]\n" + proc.stdout)
            if proc.stderr:
                parts.append("[stderr]\n" + proc.stderr)
            parts.append(f"[exit code: {proc.returncode}]")
            output, truncated = _truncate("\n".join(parts))
            return ToolResult(
                output,
                meta={
                    "command": command,
                    "exit_code": proc.returncode,
                    "duration_ms": int((time.time() - started) * 1000),
                    "truncated": truncated,
                },
                is_error=proc.returncode != 0,
            )
        except subprocess.TimeoutExpired as exc:
            output, truncated = _truncate(
                f"$ {command}\n[timed out after {timeout}s]\n"
                + (exc.stdout or "") + (exc.stderr or "")
            )
            return ToolResult(
                output,
                meta={"command": command, "timeout_s": timeout, "truncated": truncated},
                is_error=True,
            )

    def read_file(self, path: str, start_line: int | None = None, end_line: int | None = None) -> ToolResult:
        target = self.resolve(path)
        if not target.is_file():
            raise ToolError(f"not a file: {path}")
        data = target.read_bytes()
        if b"\x00" in data:
            raise ToolError(f"binary file: {path}")
        text = data.decode("utf-8", errors="replace")
        lines = text.splitlines()
        start = max(1, int(start_line)) if start_line else 1
        end = min(len(lines), int(end_line)) if end_line else len(lines)
        if start > len(lines):
            raise ToolError(f"{path} has only {len(lines)} lines")
        sliced = "\n".join(lines[start - 1 : end])
        return ToolResult(
            sliced,
            meta={"path": path, "start_line": start, "end_line": end, "total_lines": len(lines)},
        )

    def write_file(self, path: str, content: str) -> ToolResult:
        target = self.resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return ToolResult(
            f"wrote {len(content)} characters to {path}",
            meta={"path": path, "chars": len(content)},
        )

    def list_files(self, path: str = ".") -> ToolResult:
        base = self.resolve(path)
        if not base.is_dir():
            raise ToolError(f"not a directory: {path}")
        rows: list[str] = []
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            rel_dir = Path(dirpath).relative_to(self.root)
            for filename in sorted(filenames):
                file_path = Path(dirpath) / filename
                try:
                    size = file_path.stat().st_size
                except OSError:
                    size = -1
                rows.append(f"{size:>9}  {file_path.relative_to(self.root)}")
        return ToolResult("\n".join(rows) or "(empty)", meta={"path": path, "files": len(rows)})


# ---------------------------------------------------------------- tool schemas
# Chat Completions shape, strict mode: additionalProperties false and every
# property listed as required (optional fields allow null instead).

SHELL_TOOL = {
    "type": "function",
    "function": {
        "name": "shell",
        "description": "Run a shell command inside the workspace and return its output. Use it to run tests, inspect git, or check the environment.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The command to run."},
                "timeout_s": {
                    "type": ["integer", "null"],
                    "description": "Timeout in seconds, or null for the default (30).",
                },
            },
            "required": ["command", "timeout_s"],
            "additionalProperties": False,
        },
    },
}

READ_FILE_TOOL = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "Read a text file from the workspace, optionally a line range. Returned line numbers match the file.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "start_line": {"type": ["integer", "null"]},
                "end_line": {"type": ["integer", "null"]},
            },
            "required": ["path", "start_line", "end_line"],
            "additionalProperties": False,
        },
    },
}

WRITE_FILE_TOOL = {
    "type": "function",
    "function": {
        "name": "write_file",
        "description": "Create or overwrite a text file in the workspace with the full new content.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
}

LIST_FILES_TOOL = {
    "type": "function",
    "function": {
        "name": "list_files",
        "description": "List files under a workspace directory with their sizes.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
}

FINISH_TOOL = {
    "type": "function",
    "function": {
        "name": "finish",
        "description": "Finish the task. Every factual claim in the summary must be backed by a ledger receipt like E000042 or E000042:L10-L14.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "receipts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["summary", "receipts"],
            "additionalProperties": False,
        },
    },
}

WORKSPACE_TOOLS = [SHELL_TOOL, READ_FILE_TOOL, WRITE_FILE_TOOL, LIST_FILES_TOOL]
AGENT_TOOLS = WORKSPACE_TOOLS + [FINISH_TOOL]


def tool_names(tools: list[dict[str, Any]]) -> list[str]:
    return [tool["function"]["name"] for tool in tools]


def normalize_tool_calls(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Make tool calls replayable: always an id, a type and string arguments."""
    normalized: list[dict[str, Any]] = []
    for index, call in enumerate(calls):
        function = call.get("function") or {}
        arguments = function.get("arguments", "{}")
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments, ensure_ascii=False)
        normalized.append(
            {
                "id": call.get("id") or f"call_{index}_{int(time.time() * 1000)}",
                "type": "function",
                "function": {"name": function.get("name", ""), "arguments": arguments},
            }
        )
    return normalized


def describe_call(call: dict[str, Any]) -> str:
    name = call["function"]["name"]
    args = call["function"].get("arguments", "")
    return f"{name}({args})"


def parse_arguments(call: dict[str, Any]) -> dict[str, Any]:
    raw = call["function"].get("arguments") or "{}"
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToolError(f"invalid JSON arguments for {call['function']['name']}: {exc}") from exc
    if not isinstance(value, dict):
        raise ToolError(f"arguments for {call['function']['name']} must be an object")
    return value


def quote(value: str) -> str:
    return shlex.quote(value)
