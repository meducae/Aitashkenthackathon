"""Test doubles for the Anthropic SDK surface the analyst uses. Tests only: product code never imports this module.

The event builders produce the wire JSON of the documented stream events
(https://platform.claude.com/docs/en/build-with-claude/streaming), so the accumulator is tested on the shapes the
API sends. Errors are real SDK exception classes built on httpx responses, as the SDK raises them."""

from __future__ import annotations

import asyncio
import copy
import json
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx

MESSAGES_URL = "https://api.anthropic.com/v1/messages"
ALL_MODELS = ("claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5")


def _request() -> httpx.Request:
    return httpx.Request("POST", MESSAGES_URL)


# ---------------------------------------------------------------------------------------------------- events


def message_start(
    model: str = "claude-sonnet-5-5",
    *,
    input_tokens: int = 100,
    cache_read: int = 0,
    cache_write: int = 0,
    cache_write_1h: int = 0,
    message_id: str = "msg_test",
) -> dict[str, Any]:
    usage: dict[str, Any] = {
        "input_tokens": input_tokens,
        "output_tokens": 1,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write,
    }
    if cache_write_1h:
        usage["cache_creation"] = {
            "ephemeral_5m_input_tokens": cache_write - cache_write_1h,
            "ephemeral_1h_input_tokens": cache_write_1h,
        }
    return {
        "type": "message_start",
        "message": {
            "id": message_id,
            "type": "message",
            "role": "assistant",
            "content": [],
            "model": model,
            "stop_reason": None,
            "stop_sequence": None,
            "usage": usage,
        },
    }


def thinking(index: int, signature: str = "sig-1", text: str = "") -> list[dict[str, Any]]:
    """A thinking block as `display: "omitted"` streams it: empty text, then one signature_delta."""
    return [
        {
            "type": "content_block_start",
            "index": index,
            "content_block": {"type": "thinking", "thinking": "", "signature": ""},
        },
        {
            "type": "content_block_delta",
            "index": index,
            "delta": {"type": "thinking_delta", "thinking": text},
        },
        {
            "type": "content_block_delta",
            "index": index,
            "delta": {"type": "signature_delta", "signature": signature},
        },
        {"type": "content_block_stop", "index": index},
    ]


def text(index: int, value: str, chunks: int = 2) -> list[dict[str, Any]]:
    size = max(1, len(value) // chunks)
    parts = [value[i : i + size] for i in range(0, len(value), size)] or [""]
    return [
        {"type": "content_block_start", "index": index, "content_block": {"type": "text", "text": ""}},
        *(
            {"type": "content_block_delta", "index": index, "delta": {"type": "text_delta", "text": part}}
            for part in parts
        ),
        {"type": "content_block_stop", "index": index},
    ]


def tool_use(
    index: int,
    name: str,
    arguments: dict[str, Any],
    *,
    tool_id: str | None = None,
    chunks: int = 3,
    stop: bool = True,
    raw: str | None = None,
) -> list[dict[str, Any]]:
    """A client tool call whose input arrives as partial JSON fragments, as documented."""
    payload = raw if raw is not None else json.dumps(arguments)
    size = max(1, len(payload) // chunks)
    parts = [payload[i : i + size] for i in range(0, len(payload), size)]
    events: list[dict[str, Any]] = [
        {
            "type": "content_block_start",
            "index": index,
            "content_block": {
                "type": "tool_use",
                "id": tool_id or f"toolu_{index}",
                "name": name,
                "input": {},
            },
        },
        {
            "type": "content_block_delta",
            "index": index,
            "delta": {"type": "input_json_delta", "partial_json": ""},
        },
    ]
    events += [
        {
            "type": "content_block_delta",
            "index": index,
            "delta": {"type": "input_json_delta", "partial_json": part},
        }
        for part in parts
    ]
    if stop:
        events.append({"type": "content_block_stop", "index": index})
    return events


def message_end(stop_reason: str, output_tokens: int = 50) -> list[dict[str, Any]]:
    return [
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": output_tokens},
        },
        {"type": "message_stop"},
    ]


def assistant(
    *blocks: list[dict[str, Any]], stop_reason: str = "end_turn", output_tokens: int = 50, **start: Any
) -> list[dict[str, Any]]:
    events = [message_start(**start), {"type": "ping"}]
    for block in blocks:
        events.extend(block)
    return events + message_end(stop_reason, output_tokens)


# ---------------------------------------------------------------------------------------------------- errors


def api_error(
    cls: type[anthropic.APIStatusError], status: int, error_type: str, headers: dict[str, str] | None = None
) -> anthropic.APIStatusError:
    response = httpx.Response(
        status, request=_request(), headers={"request-id": "req_err", **(headers or {})}
    )
    body = {"type": "error", "error": {"type": error_type, "message": error_type}}
    return cls(f"Error code: {status} - {body}", response=response, body=body)


def stream_error(error_type: str = "overloaded_error") -> anthropic.APIStatusError:
    """What the SDK raises for `event: error` inside a stream that already returned HTTP 200."""
    body = {"type": "error", "error": {"type": error_type, "message": "Overloaded"}}
    return anthropic.APIStatusError(str(body), response=httpx.Response(200, request=_request()), body=body)


def connection_error() -> anthropic.APIConnectionError:
    return anthropic.APIConnectionError(request=_request())


def timeout_error() -> anthropic.APITimeoutError:
    return anthropic.APITimeoutError(request=_request())


# ---------------------------------------------------------------------------------------------------- client


class FakeStream:
    """Async iterator over recorded events with the `close()` and `response` the SDK's AsyncStream has."""

    def __init__(
        self,
        events: list[dict[str, Any]],
        *,
        error: BaseException | None = None,
        error_at: int | None = None,
        hang_at: int | None = None,
        hang_s: float = 30.0,
    ) -> None:
        self.events = list(events)
        self.error = error
        self.error_at = error_at
        self.hang_at = hang_at
        self.hang_s = hang_s
        self.closed = False
        self.response = httpx.Response(200, request=_request(), headers={"request-id": "req_fake"})

    def __aiter__(self) -> Any:
        return self._iterate()

    async def _iterate(self) -> Any:
        for position, event in enumerate(self.events):
            if self.error is not None and position == self.error_at:
                raise self.error
            if position == self.hang_at:
                await asyncio.sleep(self.hang_s)
            yield copy.deepcopy(event)
            await asyncio.sleep(0)

    async def close(self) -> None:
        self.closed = True


Step = list[dict[str, Any]] | FakeStream | BaseException | Callable[[dict[str, Any]], Any]


class FakeMessages:
    def __init__(self, owner: FakeAnthropic) -> None:
        self.owner = owner

    async def create(self, **params: Any) -> FakeStream:
        self.owner.requests.append(copy.deepcopy(params))
        if not self.owner.steps:
            raise AssertionError("the fake model script is exhausted")
        step = self.owner.steps.pop(0)
        if callable(step):
            step = step(params)
        if isinstance(step, BaseException):
            raise step
        stream = step if isinstance(step, FakeStream) else FakeStream(step)
        self.owner.streams.append(stream)
        return stream


class _ModelPage:
    def __init__(self, ids: list[str], error: BaseException | None) -> None:
        self.ids = ids
        self.error = error

    def __aiter__(self) -> Any:
        return self._iterate()

    async def _iterate(self) -> Any:
        if self.error is not None:
            raise self.error
        for model_id in self.ids:
            yield SimpleNamespace(id=model_id, type="model")


class FakeModels:
    def __init__(self, owner: FakeAnthropic) -> None:
        self.owner = owner

    def list(self, **params: Any) -> _ModelPage:
        self.owner.model_list_calls += 1
        return _ModelPage(list(self.owner.model_ids), self.owner.models_error)


class FakeAnthropic:
    """Scripted stand-in for `anthropic.AsyncAnthropic`: each `messages.create` consumes one step."""

    def __init__(
        self,
        steps: list[Step] | None = None,
        *,
        model_ids: tuple[str, ...] | list[str] = ALL_MODELS,
        models_error: BaseException | None = None,
    ) -> None:
        self.steps: list[Step] = list(steps or [])
        self.requests: list[dict[str, Any]] = []
        self.streams: list[FakeStream] = []
        self.model_ids = list(model_ids)
        self.models_error = models_error
        self.model_list_calls = 0
        self.messages = FakeMessages(self)
        self.models = FakeModels(self)
