"""A small, dependency-free client for SubQ Savant.

Uses only the standard library so the project runs anywhere. Savant always
reasons before answering and always samples at temperature 1, so this client
never sends a temperature. It sends a stable ``x-session-id`` so the prompt
cache can reuse the long ledger prefix across turns.
"""

from __future__ import annotations

import json
import os
import random
import ssl
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "https://api.subq.ai/v1"
DEFAULT_MODEL = "subq-savant-1.4"
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}

# The API meters tokens per minute, and a full-replay agent spends a whole
# ledger on every turn. A 1M-token ledger is 1.1M tokens per request, so five
# turns already hit the 5.5M/min ceiling and the sixth comes back as HTTP 429.
# Pace requests instead of discovering the limit by crashing.
DEFAULT_TPM = 5_500_000


class TokenPacer:
    """A token bucket that keeps requests under a tokens-per-minute limit.

    The bucket holds one minute's allowance and refills at ``limit / 60`` per
    second. Each request costs its estimated prompt size. When the bucket is
    empty, the caller sleeps exactly as long as the refill needs, which is what
    turns a 429 crash into a slower but successful run.
    """

    def __init__(self, tokens_per_minute: int, safety: float = 0.85, verbose: bool = True):
        if tokens_per_minute <= 0:
            raise ValueError("tokens_per_minute must be positive")
        self.limit = tokens_per_minute
        self.capacity = tokens_per_minute * safety
        self.rate = self.capacity / 60.0
        self.tokens = self.capacity
        self.last = time.monotonic()
        self.verbose = verbose
        self.waited = 0.0

    def wait(self, tokens: int) -> float:
        now = time.monotonic()
        self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens >= tokens:
            self.tokens -= tokens
            return 0.0
        delay = (tokens - self.tokens) / self.rate
        if self.verbose:
            print(
                f"[pace] {tokens:,} tokens requested, "
                f"{max(0, int(self.tokens)):,} left this minute "
                f"→ waiting {delay:.1f}s",
                file=sys.stderr,
                flush=True,
            )
        time.sleep(delay)
        self.waited += delay
        self.tokens = 0.0
        self.last = time.monotonic()
        return delay

    def penalize(self) -> None:
        """After a 429, assume the window is spent and start from empty."""
        self.tokens = 0.0
        self.last = time.monotonic()


def read_dotenv(path: Path) -> dict[str, str]:
    """Minimal .env reader: KEY=VALUE lines, # comments, optional quotes."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_api_key(explicit: str | None = None) -> str | None:
    """Explicit key, then the environment, then a local .env (never committed)."""
    if explicit:
        return explicit
    if os.environ.get("SUBQ_API_KEY"):
        return os.environ["SUBQ_API_KEY"]
    candidates = [Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"]
    for candidate in candidates:
        value = read_dotenv(candidate).get("SUBQ_API_KEY")
        if value:
            return value
    return None


def ssl_context() -> ssl.SSLContext:
    """A verifying context that works on python.org macOS builds too.

    Those builds ship without a CA bundle wired into OpenSSL, which shows up
    as CERTIFICATE_VERIFY_FAILED. Prefer certifi, then the OS bundle.
    """
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    for candidate in (
        "/etc/ssl/cert.pem",
        "/etc/pki/tls/certs/ca-bundle.crt",
        "/etc/ssl/certs/ca-certificates.crt",
    ):
        if Path(candidate).is_file():
            return ssl.create_default_context(cafile=candidate)
    return ssl.create_default_context()


class SavantError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, body: str | None = None):
        super().__init__(message)
        self.status = status
        self.body = body


def retry_delay(exc: urllib.error.HTTPError, attempt: int) -> float:
    """How long to wait after a retryable HTTP error.

    ``Retry-After`` wins when the server sends it. Otherwise a 429 waits out a
    full metering window, because a token-per-minute limit cannot clear in the
    two seconds that an exponential backoff would try first.
    """
    header = (exc.headers or {}).get("Retry-After") if exc.headers else None
    if header:
        try:
            return max(1.0, float(header))
        except ValueError:
            pass
    if exc.code == 429:
        return 60.0 + random.random()
    return min(60.0, (2**attempt) + random.random())


@dataclass
class SavantReply:
    content: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
    reasoning: str | None = None

    @property
    def cached_tokens(self) -> int:
        details = self.usage.get("prompt_tokens_details") or {}
        return int(details.get("cached_tokens") or 0)

    @property
    def prompt_tokens(self) -> int:
        return int(self.usage.get("prompt_tokens") or 0)

    @property
    def completion_tokens(self) -> int:
        return int(self.usage.get("completion_tokens") or 0)


class Savant:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        timeout: float = 900.0,
        max_retries: int = 5,
        session_id: str | None = None,
        reasoning_effort: str | None = None,
        tokens_per_minute: int | None = None,
    ):
        self.api_key = load_api_key(api_key)
        if not self.api_key:
            raise SavantError(
                "SUBQ_API_KEY is not set. Export it, put it in .env, or use mock mode."
            )
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.session_id = session_id
        self.reasoning_effort = reasoning_effort
        if tokens_per_minute is None:
            raw = os.environ.get("SAVANT_TPM")
            tokens_per_minute = int(raw) if raw else DEFAULT_TPM
        self.pacer = TokenPacer(tokens_per_minute) if tokens_per_minute else None

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | None = None,
        response_format: dict[str, Any] | None = None,
        reasoning_effort: str | None = None,
        max_tokens: int | None = None,
    ) -> SavantReply:
        payload: dict[str, Any] = {"model": self.model, "messages": messages}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice or "auto"
        if response_format:
            payload["response_format"] = response_format
        effort = reasoning_effort or self.reasoning_effort
        if effort:
            payload["reasoning_effort"] = effort
        if max_tokens:
            payload["max_tokens"] = max_tokens

        data = self._post("/chat/completions", payload)
        choices = data.get("choices") or [{}]
        message = choices[0].get("message") or {}
        return SavantReply(
            content=message.get("content"),
            tool_calls=message.get("tool_calls") or [],
            usage=data.get("usage") or {},
            raw=data,
            reasoning=message.get("reasoning") or message.get("reasoning_content"),
        )

    # ------------------------------------------------------------------ http
    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.session_id:
            headers["x-session-id"] = self.session_id

        url = f"{self.base_url}{path}"
        estimated = len(body) // 4 + 512
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            if self.pacer:
                self.pacer.wait(estimated)
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(
                    request, timeout=self.timeout, context=ssl_context()
                ) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                error_body = exc.read().decode("utf-8", errors="replace")
                last_error = SavantError(
                    f"Savant HTTP {exc.code}: {error_body[:500]}",
                    status=exc.code,
                    body=error_body,
                )
                if exc.code not in RETRY_STATUS or attempt == self.max_retries:
                    raise last_error
                if exc.code == 429 and self.pacer:
                    self.pacer.penalize()
                delay = retry_delay(exc, attempt)
            except urllib.error.URLError as exc:
                last_error = SavantError(f"Could not reach Savant at {url}: {exc.reason}")
                if attempt == self.max_retries:
                    raise last_error
                delay = min(30.0, (2**attempt) + random.random())
            time.sleep(delay)
        raise last_error or SavantError("Savant request failed")


class MockSavant:
    """Scripted stand-in used by tests and the offline demo.

    Each script item is a dict with ``content`` / ``tool_calls`` / ``usage``,
    or a callable ``(messages, tools) -> dict``.
    """

    def __init__(self, script: list[Any] | Any, session_id: str | None = None):
        # A callable script is reused for every call; a list is consumed in order.
        self._repeat = script if callable(script) else None
        self.script = [] if self._repeat else list(script)
        self.session_id = session_id
        self.calls: list[dict[str, Any]] = []

    @property
    def exhausted(self) -> bool:
        return not self.script and self._repeat is None

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | None = None,
        response_format: dict[str, Any] | None = None,
        reasoning_effort: str | None = None,
        max_tokens: int | None = None,
    ) -> SavantReply:
        self.calls.append(
            {
                "messages": messages,
                "tools": tools,
                "response_format": response_format,
                "reasoning_effort": reasoning_effort,
            }
        )
        if not self.script and self._repeat is None:
            raise AssertionError("MockSavant script exhausted")
        item = self._repeat if self._repeat is not None else self.script.pop(0)
        if callable(item):
            item = item(messages, tools)
        prompt_tokens = sum(len(str(m)) for m in messages) // 4
        usage = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": len(item.get("content") or "") // 4,
            "prompt_tokens_details": {"cached_tokens": item.get("cached_tokens", 0)},
        }
        usage.update(item.get("usage") or {})
        return SavantReply(
            content=item.get("content"),
            tool_calls=item.get("tool_calls") or [],
            usage=usage,
            raw=item,
        )
