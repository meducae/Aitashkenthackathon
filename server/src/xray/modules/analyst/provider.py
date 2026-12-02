"""Anthropic Messages API integration: official `anthropic` Python SDK, async client, streamed responses.

API facts verified on 2026-12-02 in the official documentation, and how this module applies them:

* Models (https://platform.claude.com/docs/en/models/overview). `claude-sonnet-5-5`, `claude-opus-5-5` and
  `claude-haiku-5-5` are current Claude API ids; dateless ids are pinned snapshots. The Models API
  (`client.models.list()`) lists the ids a key may use; `ModelCatalog` caches it and `provider_status` reports a
  configured id that is missing. Anthropic is the only provider: no fallback exists, and the base URL is pinned so an
  ANTHROPIC_BASE_URL in the environment cannot redirect requests.
* Thinking (https://platform.claude.com/docs/en/build-with-claude/thinking). All three models think adaptively by
  default and return thinking blocks with `display: "omitted"` (empty text plus a `signature`); Opus 5.5 cannot turn
  thinking off. Within a tool-use turn every thinking block must go back complete and unmodified, so the accumulated
  assistant content is replayed as received. Thinking is never shown to users. `temperature`, `top_p` and `top_k`
  return 400 on these models and a prefilled assistant turn returns 400, so none is sent.
* Effort (https://platform.claude.com/docs/en/build-with-claude/effort). `output_config.effort` takes
  low|medium|high|xhigh|max; defaults are high on Sonnet 5.5 and medium on Opus 5.5 and Haiku 5.5. Sonnet 5.5 recommends
  medium for well-specified multistep tool use. Changing effort between requests can invalidate the prompt cache, so a
  run keeps one level.
* Tool use (https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview). Client tools stop with
  `stop_reason: "tool_use"`; results return as `tool_result` blocks (`tool_use_id`, `content`, `is_error`) at the start
  of the next user message. Opus 5.5 and Sonnet 5.5 reject forced tool use (`tool_choice` any or tool) with 400
  (thinking page, "Response prefill and forced tool use"), so `tool_choice` is always `auto`. Strict tools: see
  tool_schema.py for the supported schema subset and the per-request limits.
* Streaming (https://platform.claude.com/docs/en/build-with-claude/streaming). Events: message_start (usage with input
  and cache counts), content_block_start / content_block_delta / content_block_stop, message_delta (stop_reason and
  cumulative usage), message_stop, ping and error. Tool input arrives as `input_json_delta.partial_json` fragments and
  is parsed only after content_block_stop; a tool_use without its stop is incomplete and never executed. A thinking
  block receives one signature_delta before its stop. Unknown event and delta types are ignored. An error event can
  arrive after HTTP 200 (for example overloaded_error); the SDK raises APIStatusError for it and does not retry it.
* Errors and retries (https://platform.claude.com/docs/en/api/errors). 429 rate_limit_error, 529 overloaded_error,
  500 api_error, 504 timeout_error; `retry-after` and `x-should-retry` are authoritative. The SDK would retry 408, 409,
  429 and 5xx twice by default; its retries are turned off (`max_retries=0`) and `stream_message` retries instead with
  bounded exponential backoff and jitter inside the run deadline, which also covers errors in the stream.
* Prompt caching (https://platform.claude.com/docs/en/build-with-claude/prompt-caching). `cache_control:
  {"type": "ephemeral", "ttl": "5m"|"1h"}`; prefix order tools, system, messages; at most four breakpoints. A top-level
  `cache_control` caches the growing message history automatically and takes one slot; explicit and automatic
  breakpoints must share a TTL. Requests mark the last tool and the system prompt and add the top-level breakpoint
  (three slots). The minimum cacheable prompt is 512 tokens on the 5.5 models. `input_tokens` counts only the uncached
  part; `cache_creation_input_tokens` and `cache_read_input_tokens` are reported separately.
* Pricing (https://platform.claude.com/docs/en/about-claude/pricing): PRICING below, USD per million tokens. Cache
  writes cost 1.25x (5 minutes) or 2x (1 hour) the input price; cache reads 0.05x on Opus 5.5 and Sonnet 5.5, 0.1x
  elsewhere. Haiku 5.5 is priced by prompt length: prompts over 100,000 tokens (cache reads and writes included) pay
  the higher tier. Thinking tokens are billed as output tokens.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
import random
import threading
import time
import weakref
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from typing import Any, Protocol, cast

import anthropic
import httpx
from pydantic import BaseModel, Field

from xray.contracts.analyst import AnalystStatus
from xray.core.ids import pseudonym
from xray.core.logging import log_event
from xray.core.timeutil import utcnow
from xray.modules.analyst.config import MODEL_ENV, AnalystConfig, CacheTtl, ModeLimits
from xray.modules.analyst.tool_schema import ToolDefinition

log = logging.getLogger("xray.analyst.provider")

API_BASE_URL = "https://api.anthropic.com"
_RANDOM = random.SystemRandom()


# ------------------------------------------------------------------------------------------------------- client


class MessagesApi(Protocol):
    async def create(self, **params: Any) -> Any: ...


class ModelsApi(Protocol):
    def list(self, **params: Any) -> Any: ...


class LLMClient(Protocol):
    """The part of `anthropic.AsyncAnthropic` the analyst uses. Tests substitute a fake with the same surface."""

    @property
    def messages(self) -> MessagesApi: ...

    @property
    def models(self) -> ModelsApi: ...


class ProviderNotConfigured(RuntimeError):
    pass


def key_fingerprint(cfg: AnalystConfig) -> str:
    """Identifies the configured key in caches without keeping or logging the key itself."""
    if cfg.api_key is None:
        return "none"
    return hashlib.sha256(cfg.api_key.get_secret_value().encode()).hexdigest()[:16]


_clients: dict[str, tuple[weakref.ReferenceType[asyncio.AbstractEventLoop] | None, LLMClient]] = {}
_clients_lock = threading.Lock()


def build_client(cfg: AnalystConfig) -> LLMClient:
    if cfg.api_key is None:
        raise ProviderNotConfigured("ANTHROPIC_API_KEY is not set")
    client = anthropic.AsyncAnthropic(
        api_key=cfg.api_key.get_secret_value(),
        base_url=API_BASE_URL,
        max_retries=0,  # stream_message owns the retry policy
        timeout=httpx.Timeout(cfg.request_timeout_s, connect=10.0),
    )
    return cast(LLMClient, client)


def client_for(cfg: AnalystConfig) -> LLMClient:
    """One client per key, rebuilt when the event loop changes: the SDK's HTTP pool must not cross loops."""
    loop: asyncio.AbstractEventLoop | None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    fingerprint = key_fingerprint(cfg)
    with _clients_lock:
        cached = _clients.get(fingerprint)
        if cached is not None:
            loop_ref, client = cached
            if (loop_ref() if loop_ref is not None else None) is loop:
                return client
        client = build_client(cfg)
        _clients[fingerprint] = (weakref.ref(loop) if loop is not None else None, client)
        return client


def user_ref(user_id: object, key: bytes) -> str:
    """Opaque per-user id for the request `metadata.user_id`: a keyed pseudonym, never a name or raw id."""
    return pseudonym(key, "analyst", str(user_id))


# ------------------------------------------------------------------------------------------------------- request


def build_request(
    *,
    limits: ModeLimits,
    system: str,
    tools: Sequence[ToolDefinition],
    messages: Sequence[Mapping[str, Any]],
    cache_ttl: CacheTtl = "5m",
    user: str | None = None,
) -> dict[str, Any]:
    """Messages API parameters for one streamed model request of a run.

    Sent: model, max_tokens, system (cached), tools (the last one cached), tool_choice auto, output_config.effort, a
    top-level cache_control for the message history, metadata.user_id and stream. Never sent: temperature, top_p,
    top_k, a prefilled assistant turn or a forced tool_choice (each returns 400 on the configured models)."""
    cache: dict[str, Any] = {"type": "ephemeral", "ttl": cache_ttl}
    tool_params = [tool.to_param() for tool in tools]
    if tool_params:
        tool_params[-1]["cache_control"] = dict(cache)
    params: dict[str, Any] = {
        "model": limits.model,
        "max_tokens": limits.max_tokens,
        "system": [{"type": "text", "text": system, "cache_control": dict(cache)}],
        "messages": [dict(m) for m in messages],
        "output_config": {"effort": limits.effort},
        "cache_control": dict(cache),
        "stream": True,
    }
    if tool_params:
        params["tools"] = tool_params
        params["tool_choice"] = {"type": "auto"}
    if user:
        params["metadata"] = {"user_id": user}
    return params


# ------------------------------------------------------------------------------------------------------- usage


@dataclass
class TokenUsage:
    input_tokens: int = 0  # uncached input only (tokens after the last cache breakpoint)
    output_tokens: int = 0  # includes thinking
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cache_write_1h_tokens: int = 0  # part of cache_write_tokens written with the 1-hour TTL

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
            cache_write_1h_tokens=self.cache_write_1h_tokens + other.cache_write_1h_tokens,
        )

    @property
    def prompt_tokens(self) -> int:
        """Full prompt length of a request, as the Haiku 5.5 price tiers count it."""
        return self.input_tokens + self.cache_read_tokens + self.cache_write_tokens

    @property
    def budget_tokens(self) -> int:
        """Tokens charged against run and daily budgets: input, cache writes and output (cache reads excluded)."""
        return self.input_tokens + self.cache_write_tokens + self.output_tokens


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input: float
    output: float
    cache_write_5m: float
    cache_write_1h: float
    cache_read: float


@dataclass(frozen=True)
class ModelPrice:
    base: Price
    long_prompt: Price | None = None
    long_prompt_threshold: int | None = None  # prompts with more input tokens than this use `long_prompt`
    source: str = "verified 2026-12-02, https://platform.claude.com/docs/en/about-claude/pricing"

    def for_prompt(self, prompt_tokens: int) -> Price:
        if self.long_prompt and self.long_prompt_threshold and prompt_tokens > self.long_prompt_threshold:
            return self.long_prompt
        return self.base


PRICING: dict[str, ModelPrice] = {
    "claude-opus-5-5": ModelPrice(
        Price(input=4.0, output=20.0, cache_write_5m=5.0, cache_write_1h=8.0, cache_read=0.20)
    ),
    "claude-sonnet-5-5": ModelPrice(
        Price(input=2.0, output=10.0, cache_write_5m=2.50, cache_write_1h=4.0, cache_read=0.10)
    ),
    "claude-haiku-5-5": ModelPrice(
        Price(input=0.10, output=0.50, cache_write_5m=0.125, cache_write_1h=0.20, cache_read=0.01),
        long_prompt=Price(input=0.50, output=2.50, cache_write_5m=0.625, cache_write_1h=1.0, cache_read=0.05),
        long_prompt_threshold=100_000,
    ),
}


class _PriceIn(BaseModel):
    input: float = Field(ge=0)
    output: float = Field(ge=0)
    cache_write_5m: float = Field(ge=0)
    cache_write_1h: float = Field(ge=0)
    cache_read: float = Field(ge=0)


class _ModelPriceIn(_PriceIn):
    long_prompt: _PriceIn | None = None
    long_prompt_threshold: int | None = Field(default=None, ge=1)


def pricing_table(cfg: AnalystConfig) -> dict[str, ModelPrice]:
    """The verified table, overridden or extended by XRAY_ANALYST_PRICING_JSON (marked as configured)."""
    table = dict(PRICING)
    if cfg.pricing_json:
        for model, raw in json.loads(cfg.pricing_json).items():
            parsed = _ModelPriceIn.model_validate(raw)
            long_prompt = parsed.long_prompt
            table[str(model)] = ModelPrice(
                base=Price(
                    parsed.input,
                    parsed.output,
                    parsed.cache_write_5m,
                    parsed.cache_write_1h,
                    parsed.cache_read,
                ),
                long_prompt=Price(**long_prompt.model_dump()) if long_prompt is not None else None,
                long_prompt_threshold=parsed.long_prompt_threshold,
                source="configured (XRAY_ANALYST_PRICING_JSON)",
            )
    return table


def estimate_cost(model: str, usage: TokenUsage, table: Mapping[str, ModelPrice]) -> float | None:
    """USD for one request's usage; None when the model has no price (reported, never guessed)."""
    price = table.get(model)
    if price is None:
        return None
    p = price.for_prompt(usage.prompt_tokens)
    write_1h = min(usage.cache_write_1h_tokens, usage.cache_write_tokens)
    write_5m = usage.cache_write_tokens - write_1h
    usd = (
        usage.input_tokens * p.input
        + write_5m * p.cache_write_5m
        + write_1h * p.cache_write_1h
        + usage.cache_read_tokens * p.cache_read
        + usage.output_tokens * p.output
    ) / 1_000_000
    return round(usd, 6)


# ------------------------------------------------------------------------------------------------------- errors


@dataclass(frozen=True)
class ProviderFailure:
    """A classified provider error. `message` is a safe summary: no request or response payloads, no secrets."""

    category: str  # one of xray.db.schema.ai.ERROR_CATEGORIES
    retryable: bool
    message: str
    status: int | None = None
    error_type: str | None = None
    retry_after_s: float | None = None
    request_id: str | None = None


class ProviderError(Exception):
    def __init__(self, failure: ProviderFailure, attempts: int) -> None:
        super().__init__(failure.message)
        self.failure = failure
        self.attempts = attempts

    @property
    def category(self) -> str:
        return self.failure.category


class StreamIncomplete(Exception):
    """The stream ended without message_stop (dropped connection)."""


class StreamErrorEvent(Exception):
    """An `error` event received as a plain mapping (the SDK raises APIStatusError for the same event)."""

    def __init__(self, error_type: str | None, message: str) -> None:
        super().__init__(message)
        self.error_type = error_type


_TYPE_CATEGORY: dict[str, tuple[str, bool]] = {
    "rate_limit_error": ("provider_rate_limited", True),
    "overloaded_error": ("provider_unavailable", True),
    "api_error": ("provider_unavailable", True),
    "timeout_error": ("timeout", True),
    "authentication_error": ("provider_auth", False),
    "permission_error": ("provider_auth", False),
    "billing_error": ("provider_auth", False),
    "not_found_error": ("model_not_found", False),
    "request_too_large": ("internal", False),
    "invalid_request_error": ("internal", False),
}


def _status_category(status: int) -> tuple[str, bool]:
    if status == 429:
        return "provider_rate_limited", True
    if status == 504:
        return "timeout", True
    if status in (408, 409) or status >= 500:
        return "provider_unavailable", True
    if status in (401, 402, 403):
        return "provider_auth", False
    if status == 404:
        return "model_not_found", False
    if status == 200:  # an error event inside a stream with an unknown type
        return "provider_unavailable", True
    return "internal", False


def _retry_after(headers: httpx.Headers) -> float | None:
    raw_ms = headers.get("retry-after-ms")
    if raw_ms:
        try:
            return max(0.0, float(raw_ms) / 1000.0)
        except ValueError:
            pass
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        pass
    try:
        return max(0.0, (parsedate_to_datetime(raw) - utcnow()).total_seconds())
    except (TypeError, ValueError):
        return None


def classify_error(exc: BaseException) -> ProviderFailure:
    if isinstance(exc, anthropic.APIStatusError):
        status = exc.status_code
        error_type = exc.type
        category, retryable = (
            _TYPE_CATEGORY[error_type] if error_type in _TYPE_CATEGORY else _status_category(status)
        )
        headers = exc.response.headers
        should_retry = headers.get("x-should-retry")
        if should_retry in ("true", "false"):
            retryable = should_retry == "true"
        return ProviderFailure(
            category=category,
            retryable=retryable,
            message=f"Anthropic API error {status} {error_type or ''}".strip(),
            status=status,
            error_type=error_type,
            retry_after_s=_retry_after(headers),
            request_id=exc.request_id,
        )
    if isinstance(exc, StreamErrorEvent):
        category, retryable = _TYPE_CATEGORY.get(exc.error_type or "", ("provider_unavailable", True))
        return ProviderFailure(
            category, retryable, f"Anthropic stream error {exc.error_type}", None, exc.error_type
        )
    if isinstance(exc, anthropic.APITimeoutError):
        return ProviderFailure("timeout", True, "Anthropic API request timed out")
    if isinstance(exc, anthropic.APIConnectionError):
        return ProviderFailure("provider_unavailable", True, "Anthropic API connection failed")
    if isinstance(exc, StreamIncomplete):
        return ProviderFailure("provider_unavailable", True, "Anthropic stream ended before message_stop")
    return ProviderFailure("internal", False, f"Unexpected provider client error ({type(exc).__name__})")


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 3
    base_s: float = 1.0
    max_s: float = 20.0
    max_retry_after_s: float = 60.0

    @classmethod
    def from_config(cls, cfg: AnalystConfig) -> RetryPolicy:
        return cls(cfg.max_provider_retries, cfg.retry_base_s, cfg.retry_max_s, cfg.max_retry_after_s)

    def delay(self, retry_number: int, retry_after_s: float | None, rng: random.Random) -> float | None:
        """Seconds before retry `retry_number` (1-based), or None when no retry is allowed.

        A server `retry-after` is honoured exactly (None when it exceeds max_retry_after_s). Otherwise exponential
        backoff with equal jitter: uniform in [cap/2, cap] with cap = min(max_s, base_s * 2^(n-1))."""
        if retry_number > self.max_retries:
            return None
        if retry_after_s is not None:
            return retry_after_s if retry_after_s <= self.max_retry_after_s else None
        cap = min(self.max_s, self.base_s * (2 ** (retry_number - 1)))
        return cap / 2 + rng.uniform(0.0, cap / 2)


# ------------------------------------------------------------------------------------------------------- streaming


@dataclass(frozen=True)
class ToolUse:
    id: str
    name: str
    input: dict[str, Any] | None  # None unless the block completed and its JSON parsed to an object
    complete: bool
    error: str | None = None


@dataclass
class ModelTurn:
    """One completed model request: what to replay in the next request and what to measure."""

    message_id: str | None
    model: str | None
    content: list[dict[str, Any]]  # assistant content to send back unchanged (thinking blocks included)
    stop_reason: str | None
    usage: TokenUsage
    tool_uses: list[ToolUse]
    text: str  # visible text outside tools (not shown to users; diagnostics only)
    ttft_ms: int | None
    duration_ms: int
    attempts: int
    request_id: str | None = None
    stop_details: dict[str, Any] | None = None


class StreamAccumulator:
    """Builds the assistant message from raw stream events (mappings shaped like the wire JSON)."""

    def __init__(self) -> None:
        self.message_id: str | None = None
        self.model: str | None = None
        self.stop_reason: str | None = None
        self.stop_details: dict[str, Any] | None = None
        self.usage = TokenUsage()
        self.finished = False
        self.first_content_at: float | None = None
        self._blocks: dict[int, dict[str, Any]] = {}
        self._json: dict[int, list[str]] = {}
        self._stopped: set[int] = set()

    def feed(self, event: Mapping[str, Any], now: float) -> None:
        kind = event.get("type")
        if kind == "message_start":
            message = event.get("message") or {}
            self.message_id = message.get("id")
            self.model = message.get("model")
            self._usage(message.get("usage"))
        elif kind == "content_block_start":
            index = int(event["index"])
            self._blocks[index] = dict(event.get("content_block") or {})
            if self._blocks[index].get("type") == "tool_use":
                self._json[index] = []
            self._mark_content(now)
        elif kind == "content_block_delta":
            self._delta(int(event["index"]), event.get("delta") or {})
            self._mark_content(now)
        elif kind == "content_block_stop":
            self._stopped.add(int(event["index"]))
        elif kind == "message_delta":
            delta = event.get("delta") or {}
            if delta.get("stop_reason") is not None:
                self.stop_reason = delta["stop_reason"]
            if delta.get("stop_details") is not None:
                self.stop_details = dict(delta["stop_details"])
            self._usage(event.get("usage"))
        elif kind == "message_stop":
            self.finished = True
        elif kind == "error":
            error = event.get("error") or {}
            raise StreamErrorEvent(error.get("type"), f"stream error event {error.get('type')}")
        # `ping` and event types added after this code was written are ignored, as the API versioning policy asks.

    def _mark_content(self, now: float) -> None:
        if self.first_content_at is None:
            self.first_content_at = now

    def _delta(self, index: int, delta: Mapping[str, Any]) -> None:
        block = self._blocks.get(index)
        if block is None:
            return
        kind = delta.get("type")
        if kind == "text_delta":
            block["text"] = block.get("text", "") + str(delta.get("text", ""))
        elif kind == "input_json_delta":
            self._json.setdefault(index, []).append(str(delta.get("partial_json", "")))
        elif kind == "thinking_delta":
            block["thinking"] = block.get("thinking", "") + str(delta.get("thinking", ""))
        elif kind == "signature_delta":
            block["signature"] = block.get("signature", "") + str(delta.get("signature", ""))
        elif kind == "citations_delta":
            block.setdefault("citations", []).append(delta.get("citation"))

    def _usage(self, usage: Any) -> None:
        if not isinstance(usage, Mapping):
            return
        if usage.get("input_tokens") is not None:
            self.usage.input_tokens = int(usage["input_tokens"])
        if usage.get("output_tokens") is not None:
            self.usage.output_tokens = int(usage["output_tokens"])  # cumulative in message_delta
        if usage.get("cache_read_input_tokens") is not None:
            self.usage.cache_read_tokens = int(usage["cache_read_input_tokens"])
        if usage.get("cache_creation_input_tokens") is not None:
            self.usage.cache_write_tokens = int(usage["cache_creation_input_tokens"])
        creation = usage.get("cache_creation")
        if isinstance(creation, Mapping) and creation.get("ephemeral_1h_input_tokens") is not None:
            self.usage.cache_write_1h_tokens = int(creation["ephemeral_1h_input_tokens"])

    def tool_uses(self) -> list[ToolUse]:
        uses = []
        for index in sorted(self._blocks):
            block = self._blocks[index]
            if block.get("type") != "tool_use":
                continue
            ident, name = str(block.get("id", "")), str(block.get("name", ""))
            if index not in self._stopped:
                uses.append(ToolUse(ident, name, None, False, "incomplete tool call (no content_block_stop)"))
                continue
            raw = "".join(self._json.get(index, []))
            try:
                value = json.loads(raw) if raw.strip() else dict(block.get("input") or {})
            except json.JSONDecodeError:
                uses.append(ToolUse(ident, name, None, False, "tool input is not valid JSON"))
                continue
            if not isinstance(value, dict):
                uses.append(ToolUse(ident, name, None, False, "tool input is not a JSON object"))
                continue
            uses.append(ToolUse(ident, name, value, True))
        return uses

    def history_content(self) -> list[dict[str, Any]]:
        """Assistant content for the next request: thinking blocks byte for byte, tool calls with parsed input."""
        parsed = {use.id: use for use in self.tool_uses()}
        content: list[dict[str, Any]] = []
        for index in sorted(self._blocks):
            block = self._blocks[index]
            kind = block.get("type")
            if kind == "text":
                if block.get("text"):  # the API rejects empty text blocks
                    content.append({"type": "text", "text": block["text"]})
            elif kind == "thinking":
                content.append(
                    {
                        "type": "thinking",
                        "thinking": block.get("thinking", ""),
                        "signature": block.get("signature", ""),
                    }
                )
            elif kind == "redacted_thinking":
                content.append({"type": "redacted_thinking", "data": block.get("data", "")})
            elif kind == "tool_use":
                use = parsed.get(str(block.get("id", "")))
                content.append(
                    {
                        "type": "tool_use",
                        "id": block.get("id"),
                        "name": block.get("name"),
                        "input": use.input if use is not None and use.input is not None else {},
                    }
                )
            else:
                content.append({k: v for k, v in block.items() if v is not None})
        return content

    def text(self) -> str:
        return "".join(
            str(b.get("text", "")) for _, b in sorted(self._blocks.items()) if b.get("type") == "text"
        )


def _as_mapping(event: Any) -> Mapping[str, Any]:
    if isinstance(event, Mapping):
        return event
    dump = getattr(event, "model_dump", None)
    if callable(dump):
        result = dump(mode="json")
        if isinstance(result, Mapping):
            return result
    return {}


async def _close(stream: Any) -> None:
    close = getattr(stream, "close", None)
    if not callable(close):
        return
    result = close()
    if inspect.isawaitable(result):
        await result


def _stream_request_id(stream: Any) -> str | None:
    response = getattr(stream, "response", None)
    headers = getattr(response, "headers", None)
    return headers.get("request-id") if headers is not None else None


async def stream_message(
    client: LLMClient,
    params: Mapping[str, Any],
    *,
    policy: RetryPolicy,
    deadline: float | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> ModelTurn:
    """Send one streamed request and accumulate it, retrying retryable failures within `policy` and `deadline`.

    Nothing from a failed attempt is kept: tools run only after a complete message. Cancellation propagates at once
    and closes the HTTP stream."""
    rng = rng or _RANDOM
    attempt = 0
    while True:
        attempt += 1
        started = clock()
        accumulator = StreamAccumulator()
        request_id: str | None = None
        try:
            stream = await client.messages.create(**params)
            request_id = _stream_request_id(stream)
            try:
                async for event in stream:
                    accumulator.feed(_as_mapping(event), clock())
            finally:
                await _close(stream)
            if not accumulator.finished:
                raise StreamIncomplete
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            failure = classify_error(exc)
            delay = policy.delay(attempt, failure.retry_after_s, rng) if failure.retryable else None
            if delay is not None and deadline is not None and clock() + delay >= deadline:
                delay = None
            log_event(
                log,
                logging.WARNING,
                "analyst.provider.retry" if delay is not None else "analyst.provider.failed",
                category=failure.category,
                status=failure.status,
                error_type=failure.error_type,
                attempt=attempt,
                delay_s=round(delay, 3) if delay is not None else None,
                provider_request_id=failure.request_id,
            )
            if delay is None:
                raise ProviderError(failure, attempts=attempt) from exc
            await sleep(delay)
            continue
        finished = clock()
        ttft = accumulator.first_content_at
        return ModelTurn(
            message_id=accumulator.message_id,
            model=accumulator.model,
            content=accumulator.history_content(),
            stop_reason=accumulator.stop_reason,
            usage=accumulator.usage,
            tool_uses=accumulator.tool_uses(),
            text=accumulator.text(),
            ttft_ms=round((ttft - started) * 1000) if ttft is not None else None,
            duration_ms=round((finished - started) * 1000),
            attempts=attempt,
            request_id=request_id,
            stop_details=accumulator.stop_details,
        )


# ------------------------------------------------------------------------------------------------------- models


@dataclass(frozen=True)
class ModelListing:
    ids: frozenset[str]
    fetched_at: float
    failure: ProviderFailure | None = None


@dataclass
class ModelCatalog:
    """Caches `models.list()` per key: successes for `ttl_s`, failures for `failure_ttl_s`."""

    ttl_s: float = 600.0
    failure_ttl_s: float = 60.0
    clock: Callable[[], float] = time.monotonic
    _cache: dict[str, ModelListing] = field(default_factory=dict)

    async def listing(self, client: LLMClient, key: str) -> ModelListing:
        now = self.clock()
        cached = self._cache.get(key)
        if cached is not None:
            ttl = self.ttl_s if cached.failure is None else self.failure_ttl_s
            if now - cached.fetched_at < ttl:
                return cached
        try:
            ids = set()
            async for info in client.models.list(limit=1000):
                ids.add(str(info.id))
            listing = ModelListing(frozenset(ids), now)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            failure = classify_error(exc)
            log_event(log, logging.WARNING, "analyst.models.list_failed", category=failure.category)
            listing = ModelListing(frozenset(), now, failure)
        self._cache[key] = listing
        return listing


async def provider_status(
    cfg: AnalystConfig,
    *,
    catalog: ModelCatalog,
    client_factory: Callable[[AnalystConfig], LLMClient] = client_for,
    used_tokens_today: int = 0,
) -> AnalystStatus:
    """Provider configuration for `GET /analyst/status`.

    No key: configured=false, missing=["ANTHROPIC_API_KEY"]. A key the Models API refuses (401/403): the same, since it
    cannot be used. Models API unreachable: configured=true, models_verified=false, nothing listed as missing. Listed:
    models_verified=true only when every configured id is available; otherwise `missing` names the variables
    (ANTHROPIC_STANDARD_MODEL, ...) whose ids the key cannot use."""
    models = cfg.models()

    def status(configured: bool, verified: bool, missing: list[str]) -> AnalystStatus:
        return AnalystStatus(
            configured=configured,
            models=models,
            models_verified=verified,
            missing=missing,
            daily_token_budget=cfg.daily_token_budget,
            used_tokens_today=used_tokens_today,
        )

    if not cfg.configured:
        return status(False, False, cfg.missing())
    if (
        cfg.api_key is None
    ):  # replaying recorded responses (development only): usable, but no key and no live model
        return status(True, False, cfg.missing())
    listing = await catalog.listing(client_factory(cfg), key_fingerprint(cfg))
    if listing.failure is not None:
        if listing.failure.category == "provider_auth":
            return status(False, False, ["ANTHROPIC_API_KEY"])
        return status(True, False, [])
    unavailable = [MODEL_ENV[role] for role, model in models.items() if model not in listing.ids]
    return status(True, not unavailable, unavailable)
