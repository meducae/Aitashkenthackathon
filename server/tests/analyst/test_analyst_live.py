"""Live checks against the real Anthropic API (directive 03, "Anthropic integration tests"). Skipped unless
XRAY_LIVE_TESTS=1 and ANTHROPIC_API_KEY are set:

    cd server && XRAY_LIVE_TESTS=1 ANTHROPIC_API_KEY=... uv run pytest tests/analyst/test_analyst_live.py -q

They cover authentication, model availability, a streamed request, a strict client-tool round trip with the thinking
blocks replayed, and an invalid model id. The cement verification questions need the analysis loop (Stage G)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict, Field

from xray.modules.analyst.config import AnalystConfig
from xray.modules.analyst.provider import (
    ModelCatalog,
    ProviderError,
    RetryPolicy,
    build_request,
    client_for,
    provider_status,
    stream_message,
)
from xray.modules.analyst.tool_schema import allocate_strict, define_tool

pytestmark = pytest.mark.live


class PriceLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product: str = Field(description="Product name in English, for example 'cement'")


def _config() -> AnalystConfig:
    cfg = AnalystConfig()
    assert cfg.configured, "set ANTHROPIC_API_KEY"
    return cfg


def test_live_key_and_configured_models_are_verified() -> None:
    status = asyncio.run(provider_status(_config(), catalog=ModelCatalog()))
    assert status.configured and status.models_verified, status.missing


def test_live_streamed_strict_tool_round_trip() -> None:
    cfg = _config()
    tools = allocate_strict(
        [define_tool("lookup_price", "Returns the stored test price of one product.", PriceLookup)]
    )
    assert tools[0].strict
    limits = cfg.limits("standard")
    system = (
        "You are a test assistant. Use the tool for any price question, then answer in one short sentence."
    )

    async def scenario() -> tuple[Any, Any]:
        client = client_for(cfg)
        messages: list[dict[str, Any]] = [{"role": "user", "content": "What is the test price of cement?"}]
        first = await stream_message(
            client,
            build_request(limits=limits, system=system, tools=tools, messages=messages),
            policy=RetryPolicy.from_config(cfg),
        )
        assert first.stop_reason == "tool_use"
        call = first.tool_uses[0]
        assert call.complete and call.name == "lookup_price" and isinstance(call.input, dict)
        messages += [
            {"role": "assistant", "content": first.content},
            {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": call.id, "content": "1250000 UZS per tonne"}
                ],
            },
        ]
        second = await stream_message(
            client,
            build_request(limits=limits, system=system, tools=tools, messages=messages),
            policy=RetryPolicy.from_config(cfg),
        )
        return first, second

    first, second = asyncio.run(scenario())
    assert second.stop_reason == "end_turn" and second.text
    for turn in (first, second):
        assert turn.usage.input_tokens + turn.usage.cache_read_tokens + turn.usage.cache_write_tokens > 0
        assert turn.usage.output_tokens > 0 and turn.ttft_ms is not None


def test_live_unknown_model_is_reported_as_model_not_found() -> None:
    cfg = _config()
    limits = cfg.limits("standard")
    bad = limits.__class__(**{**limits.__dict__, "model": "claude-does-not-exist-0"})
    request = build_request(
        limits=bad, system="Test.", tools=[], messages=[{"role": "user", "content": "Hi"}]
    )
    with pytest.raises(ProviderError) as caught:
        asyncio.run(stream_message(client_for(cfg), request, policy=RetryPolicy(max_retries=0)))
    assert caught.value.category == "model_not_found"
