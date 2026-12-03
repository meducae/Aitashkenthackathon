"""Recorded provider: replays Messages API responses from fixture files instead of calling Anthropic.

Used by the analyst tests and, outside production, by the real-stack check that needs no API key
(`XRAY_ANALYST_REPLAY_DIR=<dir>`; refused when XRAY_ENV=prod). Everything else in a replayed run is real: the tool
registry, the services over the current snapshot, result storage, block validation, SSE and persistence.

A fixture file is JSON:
  {"name": "...", "match": "<regex on the question>", "mode": "standard" | "deep" | "any",
   "responses": [{"stop_reason": "tool_use", "usage": {...}, "content": [<content blocks>]}, ...]}
Content blocks use the wire shapes of the Messages API: {"type": "text", "text"}, {"type": "thinking",
"signature"}, {"type": "tool_use", "id", "name", "input"}. Response i answers the request that carries i assistant
messages, so one run replays its responses in order.

Result ids are only known at run time, so strings in tool inputs may hold placeholders, replaced from the request:
  {{result:N}}    the N-th result_id (0-based; negative counts from the end) returned by successful tool calls so far
  {{history:N}}   the N-th result id named in the session history of a follow-up question
  {{selection}}   the result_id of the chart selection sent with the question
  {{lookup:COLUMN:TERM[:TERM...]}}
                  the COLUMN value of the first row, in this run's successful tool results, whose cells contain every
                  TERM (case-insensitive): a key read off the catalogue the model was given, as a model reads it, so
                  a script survives a rebuilt snapshot with new keys
Responses are streamed as the documented events (message_start, content_block_*, message_delta, message_stop)."""

from __future__ import annotations

import asyncio
import copy
import json
import re
from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

_PLACEHOLDER = re.compile(
    r"\{\{(result|history):(-?\d+)\}\}|\{\{selection\}\}|\{\{lookup:(\w+)((?::[^:{}]+)+)\}\}"
)
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
REPLAY_MODELS = ("claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5")


class ReplayError(RuntimeError):
    pass


@dataclass(frozen=True)
class Fixture:
    name: str
    match: re.Pattern[str]
    mode: str
    responses: list[dict[str, Any]]

    @classmethod
    def load(cls, path: Path) -> Fixture:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            name=str(data.get("name") or path.stem),
            match=re.compile(str(data.get("match") or ".*"), re.IGNORECASE | re.DOTALL),
            mode=str(data.get("mode") or "any"),
            responses=list(data["responses"]),
        )


def load_dir(directory: Path) -> list[Fixture]:
    return [Fixture.load(p) for p in sorted(directory.glob("*.json"))]


# ------------------------------------------------------------------------------------------- request reading


def _question(params: Mapping[str, Any]) -> str:
    first = params["messages"][0]["content"]
    if isinstance(first, str):
        return first
    texts = [p.get("text", "") for p in first if p.get("type") == "text"]
    return texts[-1] if texts else ""


def _context_text(params: Mapping[str, Any]) -> str:
    first = params["messages"][0]["content"]
    if isinstance(first, str):
        return ""
    return "\n".join(p.get("text", "") for p in first[:-1] if p.get("type") == "text")


def _tool_results(params: Mapping[str, Any]) -> Iterator[dict[str, Any]]:
    """The results of successful tool calls in this run, as the model received them, in order."""
    for message in params["messages"]:
        if message.get("role") != "user" or isinstance(message.get("content"), str):
            continue
        for part in message["content"]:
            if part.get("type") != "tool_result" or part.get("is_error"):
                continue
            try:
                payload = json.loads(part.get("content") or "{}")
            except (TypeError, json.JSONDecodeError):
                continue
            yield from payload.get("results") or []


def result_ids(params: Mapping[str, Any]) -> list[str]:
    """Result ids of successful tool results in this run, in the order the server returned them."""
    return [str(item["result_id"]) for item in _tool_results(params) if item.get("result_id")]


def lookup(params: Mapping[str, Any], column: str, terms: Sequence[str]) -> str | None:
    """The column's value in the first row shown to the model whose cells contain every term (case-insensitive)."""
    wanted = [t.casefold() for t in terms]
    for item in _tool_results(params):
        names = [c.get("name") for c in item.get("columns") or []]
        if column not in names:
            continue
        at = names.index(column)
        rows = item.get("rows") or [*(item.get("first_rows") or []), *(item.get("last_rows") or [])]
        for row in rows:
            cells = " ".join(str(c) for c in row if c is not None).casefold()
            if all(t in cells for t in wanted) and row[at] is not None:
                return str(row[at])
    return None


def history_ids(params: Mapping[str, Any]) -> list[str]:
    text = _context_text(params)
    match = re.search(r"<session_history>(.*?)</session_history>", text, re.DOTALL)
    return list(dict.fromkeys(_UUID.findall(match.group(1)))) if match else []


def selection_id(params: Mapping[str, Any]) -> str | None:
    text = _context_text(params)
    match = re.search(r"<analysis_context>\n(.*?)\n</analysis_context>", text, re.DOTALL)
    if not match:
        return None
    selection = json.loads(match.group(1)).get("chart_selection") or {}
    return selection.get("result_id")


def _substitute(value: Any, params: Mapping[str, Any]) -> Any:
    if isinstance(value, dict):
        return {k: _substitute(v, params) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute(v, params) for v in value]
    if not isinstance(value, str) or "{{" not in value:
        return value

    def repl(match: re.Match[str]) -> str:
        if match.group(3):
            found_value = lookup(params, match.group(3), match.group(4).split(":")[1:])
            if found_value is None:
                raise ReplayError(f"fixture placeholder {match.group(0)} matches no row this run was shown")
            return found_value
        if match.group(0) == "{{selection}}":
            found = selection_id(params)
            if found is None:
                raise ReplayError("fixture expects a chart selection")
            return found
        ids = result_ids(params) if match.group(1) == "result" else history_ids(params)
        index = int(match.group(2))
        try:
            return ids[index]
        except IndexError:
            raise ReplayError(f"fixture placeholder {match.group(0)} but only {len(ids)} ids") from None

    return _PLACEHOLDER.sub(repl, value)


# ------------------------------------------------------------------------------------------- events


def events_for(response: Mapping[str, Any], model: str, index: int) -> list[dict[str, Any]]:
    usage = dict(response.get("usage") or {})
    events: list[dict[str, Any]] = [
        {
            "type": "message_start",
            "message": {
                "id": f"msg_replay_{index}",
                "type": "message",
                "role": "assistant",
                "content": [],
                "model": model,
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {
                    "input_tokens": int(usage.get("input_tokens", 0)),
                    "output_tokens": 1,
                    "cache_read_input_tokens": int(usage.get("cache_read", 0)),
                    "cache_creation_input_tokens": int(usage.get("cache_write", 0)),
                },
            },
        },
        {"type": "ping"},
    ]
    for i, block in enumerate(response.get("content") or []):
        kind = block.get("type")
        if kind == "thinking":
            events += [
                {
                    "type": "content_block_start",
                    "index": i,
                    "content_block": {"type": "thinking", "thinking": "", "signature": ""},
                },
                {
                    "type": "content_block_delta",
                    "index": i,
                    "delta": {"type": "signature_delta", "signature": block.get("signature", "sig")},
                },
                {"type": "content_block_stop", "index": i},
            ]
        elif kind == "text":
            events += [
                {"type": "content_block_start", "index": i, "content_block": {"type": "text", "text": ""}},
                {
                    "type": "content_block_delta",
                    "index": i,
                    "delta": {"type": "text_delta", "text": block.get("text", "")},
                },
                {"type": "content_block_stop", "index": i},
            ]
        elif kind == "tool_use":
            payload = json.dumps(block.get("input") or {}, ensure_ascii=False)
            size = max(1, len(payload) // 3)
            events.append(
                {
                    "type": "content_block_start",
                    "index": i,
                    "content_block": {
                        "type": "tool_use",
                        "id": block.get("id") or f"toolu_replay_{index}_{i}",
                        "name": block["name"],
                        "input": {},
                    },
                }
            )
            events += [
                {
                    "type": "content_block_delta",
                    "index": i,
                    "delta": {"type": "input_json_delta", "partial_json": payload[j : j + size]},
                }
                for j in range(0, len(payload), size)
            ]
            events.append({"type": "content_block_stop", "index": i})
    events += [
        {
            "type": "message_delta",
            "delta": {"stop_reason": response.get("stop_reason", "end_turn"), "stop_sequence": None},
            "usage": {"output_tokens": int(usage.get("output_tokens", 0))},
        },
        {"type": "message_stop"},
    ]
    return events


class _Stream:
    def __init__(self, events: list[dict[str, Any]], delay_s: float) -> None:
        self.events = events
        self.delay_s = delay_s
        self.response = SimpleNamespace(headers={"request-id": "req_replay"})

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[dict[str, Any]]:
        for event in self.events:
            await asyncio.sleep(self.delay_s)
            yield copy.deepcopy(event)

    async def close(self) -> None:
        return None


class _Messages:
    def __init__(self, owner: ReplayClient) -> None:
        self.owner = owner

    async def create(self, **params: Any) -> _Stream:
        fixture = self.owner.pick(params)
        index = sum(1 for m in params["messages"] if m.get("role") == "assistant")
        if index >= len(fixture.responses):
            raise ReplayError(f"fixture {fixture.name} has no response {index}")
        response = _substitute(copy.deepcopy(fixture.responses[index]), params)
        self.owner.requests.append(params)
        return _Stream(events_for(response, str(params.get("model")), index), self.owner.delay_s)


class _ModelList:
    def __aiter__(self) -> AsyncIterator[Any]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[Any]:
        for model_id in REPLAY_MODELS:
            yield SimpleNamespace(id=model_id, type="model")


class _Models:
    def list(self, **_params: Any) -> _ModelList:
        return _ModelList()


class ReplayClient:
    """LLMClient over recorded fixtures. `fixtures` are tried in order; the first whose `match` and `mode` fit the
    question answers it."""

    def __init__(self, fixtures: list[Fixture], *, delay_s: float = 0.0) -> None:
        if not fixtures:
            raise ReplayError("no replay fixtures")
        self.fixtures = fixtures
        self.delay_s = delay_s
        self.requests: list[dict[str, Any]] = []
        self.messages = _Messages(self)
        self.models = _Models()

    def pick(self, params: Mapping[str, Any]) -> Fixture:
        question = _question(params)
        mode = "deep" if "Deep analysis mode" in json.dumps(params.get("system")) else "standard"
        for fixture in self.fixtures:
            if fixture.mode in ("any", mode) and fixture.match.search(question):
                return fixture
        raise ReplayError(f"no replay fixture matches the question ({mode})")
