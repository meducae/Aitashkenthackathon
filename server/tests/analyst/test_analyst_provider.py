"""Anthropic client layer: configuration, model verification, request parameters, stream accumulation, bounded
retries, cancellation and cost. Every model interaction goes through the scripted fake in analyst_fakes."""

from __future__ import annotations

import asyncio
import random
import uuid
from typing import Any

import anthropic
import pytest
from analyst_fakes import (
    FakeAnthropic,
    FakeStream,
    api_error,
    assistant,
    connection_error,
    message_end,
    message_start,
    stream_error,
    text,
    thinking,
    timeout_error,
    tool_use,
)
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from xray.modules.analyst.config import AnalystConfig
from xray.modules.analyst.provider import (
    ModelCatalog,
    ProviderError,
    RetryPolicy,
    TokenUsage,
    ToolUse,
    build_request,
    classify_error,
    estimate_cost,
    pricing_table,
    provider_status,
    stream_message,
    user_ref,
)
from xray.modules.analyst.tool_schema import define_tool

ENV_NAMES = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_STANDARD_MODEL",
    "ANTHROPIC_DEEP_MODEL",
    "ANTHROPIC_FAST_MODEL",
    "XRAY_ANALYST_STANDARD_MAX_TOOL_CALLS",
    "XRAY_ANALYST_PRICING_JSON",
)


@pytest.fixture()
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def config(**values: Any) -> AnalystConfig:
    return AnalystConfig(_env_file=None, **values)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


class Recorder:
    def __init__(self) -> None:
        self.sleeps: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


# ------------------------------------------------------------------------------------------------ configuration


def test_config_defaults_and_directive_env_names(clean_env: pytest.MonkeyPatch) -> None:
    cfg = config()
    assert cfg.models() == {
        "standard": "claude-sonnet-5-5",
        "deep": "claude-opus-5-5",
        "fast": "claude-haiku-5-5",
    }
    assert cfg.configured is False and cfg.missing() == ["ANTHROPIC_API_KEY"]
    standard, deep = cfg.limits("standard"), cfg.limits("deep")
    assert (standard.model, standard.effort, standard.max_tool_calls, standard.timeout_s) == (
        "claude-sonnet-5-5",
        "medium",
        8,
        90.0,
    )
    assert (deep.model, deep.effort, deep.max_tool_calls, deep.timeout_s) == (
        "claude-opus-5-5",
        "high",
        25,
        360.0,
    )

    clean_env.setenv("ANTHROPIC_API_KEY", "  sk-ant-test-key  ")
    clean_env.setenv("ANTHROPIC_DEEP_MODEL", "claude-opus-5-5-custom")
    clean_env.setenv("ANTHROPIC_FAST_MODEL", "")  # empty means the default, as server/.env.example ships it
    clean_env.setenv("XRAY_ANALYST_STANDARD_MAX_TOOL_CALLS", "5")
    cfg = config()
    assert cfg.configured and cfg.api_key is not None
    assert cfg.api_key.get_secret_value() == "sk-ant-test-key"
    assert "sk-ant-test-key" not in repr(cfg)
    assert cfg.deep_model == "claude-opus-5-5-custom" and cfg.fast_model == "claude-haiku-5-5"
    assert cfg.limits("standard").max_tool_calls == 5


def test_empty_key_is_missing_and_bad_pricing_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("ANTHROPIC_API_KEY", "   ")
    assert config().configured is False
    clean_env.setenv("XRAY_ANALYST_PRICING_JSON", "[1, 2]")
    with pytest.raises(ValidationError):
        config()


# ------------------------------------------------------------------------------------------------ status


def test_status_without_key_reports_missing_and_calls_nothing(clean_env: pytest.MonkeyPatch) -> None:
    def no_client(_: AnalystConfig) -> Any:
        raise AssertionError("no client may be built without a key")

    status = run(
        provider_status(config(), catalog=ModelCatalog(), client_factory=no_client, used_tokens_today=1234)
    )
    assert status.configured is False
    assert status.models_verified is False
    assert status.missing == ["ANTHROPIC_API_KEY"]
    assert status.provider == "anthropic"
    assert status.models["deep"] == "claude-opus-5-5"
    assert status.daily_token_budget == 3_000_000 and status.used_tokens_today == 1234


def test_status_verifies_model_ids_with_a_cached_models_list(clean_env: pytest.MonkeyPatch) -> None:
    fake = FakeAnthropic()
    now = [1000.0]
    catalog = ModelCatalog(ttl_s=600.0, clock=lambda: now[0])
    cfg = config(api_key="sk-test")

    status = run(provider_status(cfg, catalog=catalog, client_factory=lambda _: fake))
    assert status.configured and status.models_verified and status.missing == []
    run(provider_status(cfg, catalog=catalog, client_factory=lambda _: fake))
    assert fake.model_list_calls == 1, "a second status within the TTL must use the cache"
    now[0] += 601.0
    run(provider_status(cfg, catalog=catalog, client_factory=lambda _: fake))
    assert fake.model_list_calls == 2


def test_status_names_the_variable_of_an_unavailable_model(clean_env: pytest.MonkeyPatch) -> None:
    fake = FakeAnthropic(model_ids=["claude-sonnet-5-5", "claude-haiku-5-5"])
    status = run(
        provider_status(config(api_key="sk-test"), catalog=ModelCatalog(), client_factory=lambda _: fake)
    )
    assert status.configured is True
    assert status.models_verified is False
    assert status.missing == ["ANTHROPIC_DEEP_MODEL"]


def test_status_with_a_refused_key_or_unreachable_api(clean_env: pytest.MonkeyPatch) -> None:
    refused = FakeAnthropic(
        models_error=api_error(anthropic.AuthenticationError, 401, "authentication_error")
    )
    status = run(
        provider_status(config(api_key="sk-bad"), catalog=ModelCatalog(), client_factory=lambda _: refused)
    )
    assert (status.configured, status.models_verified, status.missing) == (
        False,
        False,
        ["ANTHROPIC_API_KEY"],
    )

    offline = FakeAnthropic(models_error=connection_error())
    status = run(
        provider_status(config(api_key="sk-test"), catalog=ModelCatalog(), client_factory=lambda _: offline)
    )
    assert (status.configured, status.models_verified, status.missing) == (True, False, [])


# ------------------------------------------------------------------------------------------------ request


class _Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str = Field(default="", max_length=120)


class _Fetch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_key: str = Field(max_length=80)
    limit: int = Field(default=20, ge=1, le=100)


def test_request_parameters_follow_the_verified_rules(clean_env: pytest.MonkeyPatch) -> None:
    cfg = config()
    tools = [
        define_tool("search_products", "Find products.", _Lookup),
        define_tool("fetch", "Fetch.", _Fetch),
    ]
    messages = [{"role": "user", "content": [{"type": "text", "text": "Sement narxi?"}]}]
    params = build_request(
        limits=cfg.limits("standard"), system="SYSTEM", tools=tools, messages=messages, user="ana_x"
    )

    for forbidden in ("temperature", "top_p", "top_k", "thinking"):
        assert forbidden not in params
    assert params["model"] == "claude-sonnet-5-5" and params["max_tokens"] == 16_000
    assert params["stream"] is True
    assert params["tool_choice"] == {"type": "auto"}, "forced tool use returns 400 on Opus/Sonnet 5.5"
    assert params["output_config"] == {"effort": "medium"}
    cache = {"type": "ephemeral", "ttl": "5m"}
    assert params["system"] == [{"type": "text", "text": "SYSTEM", "cache_control": cache}]
    assert params["cache_control"] == cache, "top-level automatic caching of the message history"
    assert params["tools"][-1]["cache_control"] == cache
    assert "cache_control" not in params["tools"][0]
    assert params["metadata"] == {"user_id": "ana_x"}
    assert params["messages"] == messages and params["messages"][0] is not messages[0]

    deep = build_request(limits=cfg.limits("deep"), system="SYSTEM", tools=[], messages=messages)
    assert deep["model"] == "claude-opus-5-5" and deep["output_config"] == {"effort": "high"}
    assert "tools" not in deep and "tool_choice" not in deep and "metadata" not in deep


def test_user_reference_is_an_opaque_stable_pseudonym() -> None:
    user_id = uuid.uuid4()
    ref = user_ref(user_id, b"key-1")
    assert ref == user_ref(user_id, b"key-1") and ref != user_ref(user_id, b"key-2")
    assert str(user_id) not in ref and str(user_id).replace("-", "") not in ref


# ------------------------------------------------------------------------------------------------ streaming

ARGS = {"product_key": ["cement~fx000001"], "freq": "week"}


def _tool_round_events() -> list[dict[str, Any]]:
    return assistant(
        thinking(0, signature="sig-A"),
        text(1, "Tekshiraman."),
        tool_use(2, "get_market_price_history", ARGS),
        stop_reason="tool_use",
        output_tokens=180,
        input_tokens=1200,
        cache_read=3000,
        cache_write=500,
    )


def _check_tool_round(turn: Any) -> None:
    assert turn.stop_reason == "tool_use"
    assert turn.tool_uses == [ToolUse("toolu_2", "get_market_price_history", ARGS, True)]
    assert turn.content == [
        {"type": "thinking", "thinking": "", "signature": "sig-A"},
        {"type": "text", "text": "Tekshiraman."},
        {"type": "tool_use", "id": "toolu_2", "name": "get_market_price_history", "input": ARGS},
    ]
    assert turn.usage == TokenUsage(
        input_tokens=1200, output_tokens=180, cache_read_tokens=3000, cache_write_tokens=500
    )
    assert turn.text == "Tekshiraman."
    assert turn.attempts == 1 and turn.request_id == "req_fake"
    assert turn.ttft_ms is not None and 0 <= turn.ttft_ms <= turn.duration_ms


def test_stream_accumulates_thinking_text_and_tool_input() -> None:
    fake = FakeAnthropic([_tool_round_events()])
    turn = run(stream_message(fake, {"model": "claude-sonnet-5-5"}, policy=RetryPolicy()))
    _check_tool_round(turn)
    assert fake.streams[0].closed


def test_stream_accumulates_sdk_event_objects() -> None:
    """In production the SDK yields typed event models (it drops `ping` itself); they take the same path."""
    adapter: TypeAdapter[Any] = TypeAdapter(anthropic.types.RawMessageStreamEvent)
    events = [adapter.validate_python(e) for e in _tool_round_events() if e["type"] != "ping"]
    assert not isinstance(events[0], dict)
    fake = FakeAnthropic([FakeStream(events)])
    _check_tool_round(run(stream_message(fake, {"model": "claude-sonnet-5-5"}, policy=RetryPolicy())))


def test_unknown_events_and_deltas_are_ignored() -> None:
    events = _tool_round_events()
    events.insert(2, {"type": "some_future_event", "payload": {"x": 1}})
    events.insert(4, {"type": "content_block_delta", "index": 0, "delta": {"type": "future_delta", "v": 1}})
    _check_tool_round(run(stream_message(FakeAnthropic([events]), {}, policy=RetryPolicy())))


def test_incomplete_or_malformed_tool_input_is_never_complete() -> None:
    cut = assistant(tool_use(0, "fetch", {"product_key": "cement"}, stop=False), stop_reason="max_tokens")
    turn = run(stream_message(FakeAnthropic([cut]), {}, policy=RetryPolicy()))
    assert turn.stop_reason == "max_tokens"
    assert turn.tool_uses[0].complete is False and turn.tool_uses[0].input is None

    broken = assistant(tool_use(0, "fetch", {}, raw='{"product_key": '), stop_reason="tool_use")
    use = run(stream_message(FakeAnthropic([broken]), {}, policy=RetryPolicy())).tool_uses[0]
    assert use.complete is False and use.error == "tool input is not valid JSON"

    not_object = assistant(tool_use(0, "fetch", {}, raw="[1, 2]"), stop_reason="tool_use")
    use = run(stream_message(FakeAnthropic([not_object]), {}, policy=RetryPolicy())).tool_uses[0]
    assert use.complete is False and use.error == "tool input is not a JSON object"

    no_args = assistant(tool_use(0, "list_available_datasets", {}, raw=""), stop_reason="tool_use")
    use = run(stream_message(FakeAnthropic([no_args]), {}, policy=RetryPolicy())).tool_uses[0]
    assert use.complete is True and use.input == {}


def test_empty_text_blocks_are_not_replayed() -> None:
    events = assistant(
        thinking(0), text(1, ""), tool_use(2, "fetch", {"product_key": "c"}), stop_reason="tool_use"
    )
    turn = run(stream_message(FakeAnthropic([events]), {}, policy=RetryPolicy()))
    assert [block["type"] for block in turn.content] == ["thinking", "tool_use"]


# ------------------------------------------------------------------------------------------------ retries


def test_rate_limit_and_overload_are_retried_honouring_retry_after() -> None:
    recorder = Recorder()
    fake = FakeAnthropic(
        [
            api_error(anthropic.RateLimitError, 429, "rate_limit_error", {"retry-after": "2"}),
            api_error(anthropic.OverloadedError, 529, "overloaded_error"),
            assistant(text(0, "Tayyor.")),
        ]
    )
    policy = RetryPolicy(max_retries=3, base_s=1.0, max_s=8.0)
    turn = run(stream_message(fake, {}, policy=policy, sleep=recorder.sleep, rng=random.Random(7)))
    assert turn.text == "Tayyor." and turn.attempts == 3 and len(fake.requests) == 3
    assert recorder.sleeps[0] == 2.0, "retry-after is authoritative"
    assert 1.0 <= recorder.sleeps[1] <= 2.0, "second retry: equal jitter within [cap/2, cap], cap = 2 s"


def test_an_error_event_inside_a_200_stream_is_retried() -> None:
    recorder = Recorder()
    failing = FakeStream(_tool_round_events(), error=stream_error("overloaded_error"), error_at=4)
    fake = FakeAnthropic([failing, _tool_round_events()])
    turn = run(stream_message(fake, {}, policy=RetryPolicy(base_s=0.0), sleep=recorder.sleep))
    assert turn.attempts == 2 and failing.closed
    assert turn.tool_uses[0].input == ARGS, "nothing from the failed attempt is kept"
    assert len(recorder.sleeps) == 1


def test_retries_are_bounded() -> None:
    recorder = Recorder()
    errors = [
        api_error(anthropic.RateLimitError, 429, "rate_limit_error", {"retry-after": "0"}) for _ in range(6)
    ]
    fake = FakeAnthropic(list(errors))
    with pytest.raises(ProviderError) as caught:
        run(stream_message(fake, {}, policy=RetryPolicy(max_retries=3), sleep=recorder.sleep))
    assert caught.value.category == "provider_rate_limited"
    assert caught.value.attempts == 4 and len(fake.requests) == 4 and recorder.sleeps == [0.0, 0.0, 0.0]
    assert caught.value.failure.request_id == "req_err"


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (api_error(anthropic.AuthenticationError, 401, "authentication_error"), "provider_auth"),
        (api_error(anthropic.PermissionDeniedError, 403, "permission_error"), "provider_auth"),
        (api_error(anthropic.NotFoundError, 404, "not_found_error"), "model_not_found"),
        (api_error(anthropic.BadRequestError, 400, "invalid_request_error"), "internal"),
        (
            api_error(anthropic.OverloadedError, 529, "overloaded_error", {"x-should-retry": "false"}),
            "provider_unavailable",
        ),
    ],
)
def test_non_retryable_errors_fail_on_the_first_attempt(error: Exception, category: str) -> None:
    fake = FakeAnthropic([error, assistant(text(0, "never reached"))])
    with pytest.raises(ProviderError) as caught:
        run(stream_message(fake, {}, policy=RetryPolicy(base_s=0.0)))
    assert caught.value.category == category and caught.value.attempts == 1 and len(fake.requests) == 1


def test_the_run_deadline_stops_retrying() -> None:
    fake = FakeAnthropic(
        [api_error(anthropic.OverloadedError, 529, "overloaded_error"), assistant(text(0, "x"))]
    )
    with pytest.raises(ProviderError) as caught:
        run(stream_message(fake, {}, policy=RetryPolicy(base_s=1.0), deadline=100.0, clock=lambda: 99.9))
    assert caught.value.category == "provider_unavailable" and caught.value.attempts == 1


def test_a_stream_without_message_stop_counts_as_unavailable() -> None:
    dropped = [message_start(), *text(0, "yarim"), *message_end("end_turn")[:1]]
    fake = FakeAnthropic([list(dropped), list(dropped)])
    with pytest.raises(ProviderError) as caught:
        run(stream_message(fake, {}, policy=RetryPolicy(max_retries=1, base_s=0.0)))
    assert caught.value.category == "provider_unavailable" and caught.value.attempts == 2


def test_error_classification_of_transport_failures() -> None:
    assert classify_error(connection_error()).category == "provider_unavailable"
    assert classify_error(connection_error()).retryable is True
    assert classify_error(timeout_error()).category == "timeout"
    assert classify_error(stream_error("rate_limit_error")).category == "provider_rate_limited"
    assert classify_error(ValueError("bug")).category == "internal"
    assert classify_error(ValueError("bug")).retryable is False


def test_backoff_delays_stay_within_their_bounds() -> None:
    policy = RetryPolicy(max_retries=6, base_s=1.0, max_s=8.0, max_retry_after_s=30.0)
    rng = random.Random(1)
    for retry_number in range(1, 7):
        cap = min(8.0, 2 ** (retry_number - 1))
        for _ in range(50):
            delay = policy.delay(retry_number, None, rng)
            assert delay is not None and cap / 2 <= delay <= cap
    assert policy.delay(7, None, rng) is None
    assert policy.delay(1, 31.0, rng) is None, "a retry-after beyond the allowed wait ends the retries"


def test_cancellation_closes_the_stream_and_is_not_retried() -> None:
    async def scenario() -> FakeStream:
        stream = FakeStream(assistant(text(0, "sekin")), hang_at=2, hang_s=30.0)
        fake = FakeAnthropic([stream, assistant(text(0, "never"))])
        task = asyncio.create_task(stream_message(fake, {}, policy=RetryPolicy(base_s=0.0)))
        for _ in range(100):
            await asyncio.sleep(0.01)
            if fake.streams:
                break
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert len(fake.requests) == 1
        return stream

    assert run(scenario()).closed


# ------------------------------------------------------------------------------------------------ cost


def test_cost_uses_the_verified_prices(clean_env: pytest.MonkeyPatch) -> None:
    table = pricing_table(config())
    sonnet = TokenUsage(
        input_tokens=1000, output_tokens=500, cache_read_tokens=10_000, cache_write_tokens=2000
    )
    assert estimate_cost("claude-sonnet-5-5", sonnet, table) == pytest.approx(0.013)
    one_hour = TokenUsage(cache_write_tokens=1000, cache_write_1h_tokens=1000)
    assert estimate_cost("claude-opus-5-5", one_hour, table) == pytest.approx(0.008)
    assert estimate_cost("claude-opus-5-5", TokenUsage(output_tokens=1000), table) == pytest.approx(0.02)
    # Haiku 5.5 tiers on the full prompt length, cache reads and writes included.
    at_threshold = TokenUsage(input_tokens=100_000, output_tokens=1000)
    assert estimate_cost("claude-haiku-5-5", at_threshold, table) == pytest.approx(0.0105)
    over = TokenUsage(input_tokens=50_000, cache_read_tokens=60_000)
    assert estimate_cost("claude-haiku-5-5", over, table) == pytest.approx(0.028)
    assert estimate_cost("claude-unknown-1", sonnet, table) is None


def test_pricing_can_be_configured_and_budget_tokens_exclude_cache_reads(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv(
        "XRAY_ANALYST_PRICING_JSON",
        '{"claude-test-1": {"input": 1, "output": 2, "cache_write_5m": 1.25, "cache_write_1h": 2,'
        ' "cache_read": 0.1}}',
    )
    table = pricing_table(config())
    assert estimate_cost("claude-test-1", TokenUsage(input_tokens=1_000_000), table) == pytest.approx(1.0)
    assert table["claude-test-1"].source.startswith("configured")
    assert table["claude-sonnet-5-5"].source.startswith("verified")
    usage = TokenUsage(input_tokens=10, output_tokens=20, cache_read_tokens=1000, cache_write_tokens=30)
    assert usage.budget_tokens == 60 and usage.prompt_tokens == 1040
    assert (usage + usage).budget_tokens == 120
