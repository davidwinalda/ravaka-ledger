"""The agent loop: act, append everything to the ledger, replay the whole thing.

Each turn sends the complete ledger back to Savant. Nothing is trimmed or
summarized. The only hard stop is the context budget, which raises instead of
silently dropping history.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .context import SYSTEM_PROMPT, check_budget, estimate_tokens, to_messages
from .events import Ledger
from .receipts import ReceiptCheck, validate_receipts
from .tools import (
    AGENT_TOOLS,
    ToolError,
    ToolResult,
    Workspace,
    normalize_tool_calls,
    parse_arguments,
)


@dataclass
class AgentConfig:
    max_steps: int = 40
    max_context_tokens: int = 400_000
    max_tokens: int = 8192
    reasoning_effort: str | None = None
    screen_frames: bool = True


class AgentLimitError(RuntimeError):
    pass


@dataclass
class AgentOutcome:
    finished: bool
    summary: str = ""
    receipts: list[str] = field(default_factory=list)
    checks: list[ReceiptCheck] = field(default_factory=list)
    steps: int = 0
    stop_reason: str = ""


class Agent:
    def __init__(
        self,
        ledger: Ledger,
        savant,
        workspace: Workspace,
        config: AgentConfig | None = None,
        system_prompt: str = SYSTEM_PROMPT,
        progress=None,
    ):
        self.ledger = ledger
        self.savant = savant
        self.workspace = workspace
        self.config = config or AgentConfig()
        self.system_prompt = system_prompt
        self.progress = progress

    def _messages(self) -> list[dict]:
        return [{"role": "system", "content": self.system_prompt}] + to_messages(
            self.ledger.events()
        )

    def _append_screen(self, name: str, args: dict, result) -> None:
        if not self.config.screen_frames:
            return
        tail = "\n".join((result.output.splitlines() or [""])[-6:])
        status = "error" if result.is_error else "ok"
        self.ledger.append(
            "screen",
            "computer",
            f"$ {name} {json.dumps(args, ensure_ascii=False)[:160]}\n{tail}\n[status: {status}]",
            meta={"tool": name},
        )

    def run(self, goal: str, max_steps: int | None = None) -> AgentOutcome:
        """Append the goal, then act until the ledger records a finish.

        Safe to call on a ledger that already has history: that is how a
        session resumes. The goal is appended only once, steps already spent
        count against the budget, and a session that already finished is
        reported from its own record instead of being run again.
        """
        steps_allowed = max_steps or self.config.max_steps
        done = self._completed()
        if done is not None:
            return done

        if not any(event.kind == "user" for event in self.ledger.events()):
            self.ledger.append("user", "user", goal)
        spent = sum(1 for event in self.ledger.events() if event.kind == "assistant")

        for step in range(spent + 1, spent + steps_allowed + 1):
            messages = self._messages()
            check_budget(messages, self.config.max_context_tokens)
            if self.progress:
                self.progress(
                    f"[step {step}] {len(self.ledger)} events, "
                    f"~{estimate_tokens(messages):,} tokens sent"
                )
            reply = self.savant.chat(
                messages,
                tools=AGENT_TOOLS,
                tool_choice="auto",
                reasoning_effort=self.config.reasoning_effort,
                max_tokens=self.config.max_tokens,
            )

            calls = normalize_tool_calls(reply.tool_calls)
            self.ledger.append(
                "assistant",
                "agent",
                reply.content or "",
                meta={
                    "tool_calls": calls,
                    "usage": reply.usage,
                },
            )

            if not calls:
                self.ledger.append(
                    "observation",
                    "system",
                    "No tool call was made. Call a tool, or call finish(summary, receipts) "
                    "when the task is complete.",
                )
                continue

            finished: AgentOutcome | None = None
            for call in calls:
                name = call["function"]["name"]
                try:
                    args = parse_arguments(call)
                except ToolError as exc:
                    self.ledger.append(
                        "tool_result",
                        f"tool:{name}",
                        str(exc),
                        meta={
                            "tool_call_id": call["id"],
                            "name": name,
                            "args": {},
                            "is_error": True,
                        },
                    )
                    continue

                if name == "finish":
                    raw_receipts = args.get("receipts") or []
                    checks = validate_receipts(raw_receipts, self.ledger)
                    bad = [check for check in checks if not check.ok]
                    if bad:
                        details = "\n".join(
                            f"- {check.receipt.raw or check.receipt.event_id}: {check.reason}"
                            for check in bad
                        )
                        self.ledger.append(
                            "tool_result",
                            "tool:finish",
                            "The finish was rejected: these receipts do not resolve "
                            "against the ledger. Fix them and call finish again.\n" + details,
                            meta={
                                "tool_call_id": call["id"],
                                "name": name,
                                "args": args,
                                "is_error": True,
                            },
                        )
                        continue

                    self.ledger.append(
                        "tool_result",
                        "tool:finish",
                        "Task marked complete.",
                        meta={
                            "tool_call_id": call["id"],
                            "name": name,
                            "args": args,
                            "is_error": False,
                        },
                    )
                    finished = AgentOutcome(
                        finished=True,
                        summary=args.get("summary", ""),
                        receipts=list(raw_receipts),
                        checks=checks,
                        steps=step,
                    )
                    continue

                try:
                    result = self.workspace.execute(name, args)
                except ToolError as exc:
                    result = ToolResult(str(exc), is_error=True)
                self.ledger.append(
                    "tool_result",
                    f"tool:{name}",
                    result.output,
                    meta={
                        "tool_call_id": call["id"],
                        "name": name,
                        "args": args,
                        "is_error": result.is_error,
                        **result.meta,
                    },
                )
                self._append_screen(name, args, result)

            if finished is not None:
                return finished

        return AgentOutcome(
            finished=False,
            steps=spent + steps_allowed,
            stop_reason=f"hit the {steps_allowed}-step limit",
        )

    def _completed(self) -> AgentOutcome | None:
        """Rebuild the finish outcome if the ledger already recorded one.

        The ledger is the only state, so a restart re-derives its own result
        from the file rather than from memory or a checkpoint.
        """
        for event in reversed(self.ledger.events()):
            if event.source != "tool:finish" or event.meta.get("is_error"):
                continue
            if "Task marked complete" not in event.content:
                continue
            args = event.meta.get("args") or {}
            receipts = list(args.get("receipts") or [])
            checks = validate_receipts(receipts, self.ledger)
            steps = sum(1 for item in self.ledger.events() if item.kind == "assistant")
            return AgentOutcome(
                finished=True,
                summary=args.get("summary", ""),
                receipts=receipts,
                checks=checks,
                steps=steps,
                stop_reason="already finished",
            )
        return None
