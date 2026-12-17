"""Render the ledger as conversation, and keep it inside the context budget.

The full-replay invariant: appending new events must never change the
rendering of older events. That keeps the prompt prefix stable, so SubQ's
prompt cache can reuse it turn after turn.
"""

from __future__ import annotations

import json
from typing import Any, Iterable

from .events import Event

DEFAULT_MAX_CONTEXT_TOKENS = 400_000
SAVANT_CONTEXT_TOKENS = 4_000_000

SYSTEM_PROMPT = """\
You are Ravaka, an always-on AI colleague with your own computer.

What you see is the complete, immutable ledger of this session: every message, \
tool call, tool result and screen observation, from the first event to now. \
Nothing has been summarized or dropped. You are the only reader who gets to see \
all of it at once, so reason across the whole history instead of just the last \
message.

Ledger rules:
- Every block starts with its ledger id, like [E000042].
- Content lines can be cited as [E000042:L10-L14] (1-based, inclusive).
- When you state a fact that came from the ledger, cite it. An answer whose \
receipts do not resolve is rejected and sent back to you.
- The ledger is append-only. You cannot edit the past; you can only add to it.

Working rules:
- Act with the tools you are given. Inspect before you change anything.
- Prefer one tool call that does a lot over many tiny calls.
- When the task is done, call finish with a concise summary and receipts.
"""


def _event_messages(event: Event) -> list[dict[str, Any]]:
    tag = f"[{event.id}]"

    if event.kind == "user":
        return [{"role": "user", "content": f"{tag} {event.content}"}]

    if event.kind == "assistant":
        message: dict[str, Any] = {
            "role": "assistant",
            "content": f"{tag} {event.content}" if event.content else tag,
        }
        calls = event.meta.get("tool_calls") or []
        if calls:
            message["tool_calls"] = calls
        return [message]

    if event.kind == "tool_result":
        call_id = event.meta.get("tool_call_id") or "unknown"
        return [
            {
                "role": "tool",
                "tool_call_id": call_id,
                "content": f"{tag}\n{event.content}",
            }
        ]

    # observations, screen frames, notes and system messages are all input
    label = event.kind
    return [
        {
            "role": "user",
            "content": f"{tag} <{label} source={event.source}>\n{event.content}",
        }
    ]


def to_messages(events: Iterable[Event]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for event in events:
        messages.extend(_event_messages(event))
    return messages


def _content_text(message: dict[str, Any]) -> str:
    parts: list[str] = []
    content = message.get("content")
    if isinstance(content, str):
        parts.append(content)
    elif isinstance(content, list):
        parts.append(json.dumps(content, ensure_ascii=False))
    for call in message.get("tool_calls") or []:
        parts.append(call.get("function", {}).get("name", ""))
        parts.append(str(call.get("function", {}).get("arguments", "")))
    return "\n".join(parts)


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """Conservative-enough character heuristic (about 3 chars per token for code)."""
    chars = sum(len(_content_text(message)) for message in messages)
    return chars // 3 + len(messages) * 8


class ContextOverflow(RuntimeError):
    pass


def check_budget(messages: list[dict[str, Any]], max_tokens: int) -> int:
    used = estimate_tokens(messages)
    if used > max_tokens:
        raise ContextOverflow(
            f"context is ~{used:,} tokens, over the {max_tokens:,} budget. "
            "The ledger does not drop events: raise the budget, split the session, "
            "or shrink what a tool returns."
        )
    return used
