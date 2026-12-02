"""Run-loop limits and failures through the SSE endpoint with the scripted provider: tool-call limit, run token
budget, wall-clock timeout, provider errors, refusal, cancellation and a client that goes away."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from typing import Any

import anthropic
import pytest
from analyst_fakes import FakeAnthropic, FakeStream, api_error, assistant, message_start, text, tool_use
from analyst_helpers import analyst_config, ask, kinds, new_session, of
from sqlalchemy import select

from xray.contracts.analyst import SessionState
from xray.core.timeutil import tashkent_today
from xray.db.schema import ai, iam
from xray.modules.analyst import router as analyst_router
from xray.modules.analyst import runner, store
from xray.modules.analyst.runner import AnalystRun, RunInput, error_category

pytestmark = pytest.mark.usefixtures("analyst_snapshot")

LIMITATION = {
    "block": {
        "type": "limitation",
        "text": "Vositalar chegarasi sababli tahlil to‘liq emas.",
        "severity": "material",
    }
}


@pytest.fixture()
def scripted(app, no_provider_network) -> Iterator[Any]:  # type: ignore[no-untyped-def]
    """`scripted(steps, **config)` wires a FakeAnthropic with these steps and this configuration into the app."""
    guard = app.dependency_overrides.get(analyst_router.llm_client_factory)

    def use(steps: list[Any], **config: Any) -> FakeAnthropic:
        fake = FakeAnthropic(steps)
        cfg = analyst_config(max_provider_retries=0, **config)
        app.dependency_overrides[analyst_router.analyst_config] = lambda: cfg
        app.dependency_overrides[analyst_router.llm_client_factory] = lambda: lambda _cfg: fake
        return fake

    yield use
    app.dependency_overrides.pop(analyst_router.analyst_config, None)
    if guard is not None:
        app.dependency_overrides[analyst_router.llm_client_factory] = guard


def _run_row(engine, run_id: str) -> Any:  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        return conn.execute(select(ai.analysis_runs).where(ai.analysis_runs.c.id == uuid.UUID(run_id))).one()


def test_tool_call_limit_rejects_further_calls(client, users, engine, scripted) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    fake = scripted(
        [
            assistant(
                tool_use(0, "list_available_datasets", {"query": "sugar"}, tool_id="t1"),
                tool_use(1, "list_available_datasets", {"query": "flour"}, tool_id="t2"),
                stop_reason="tool_use",
            ),
            assistant(tool_use(0, "emit_block", LIMITATION, tool_id="t3"), stop_reason="tool_use"),
            assistant(text(0, "")),
        ],
        standard_max_tool_calls=1,
    )
    events = ask(client, new_session(client), "Chegarani tekshirish")
    assert [e["status"] for e in of(events, "tool.finished")] == ["succeeded", "rejected"]
    assert kinds(events)[-1] == "run.finished" and of(events, "run.finished")[0]["tool_call_count"] == 1
    rejection = fake.requests[1]["messages"][-1]["content"][1]
    assert rejection["is_error"] and "limit of 1 tool calls" in rejection["content"]


def test_run_token_budget_stops_the_loop(client, users, engine, scripted) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    fake = scripted(
        [
            [
                message_start(input_tokens=5_000),
                *assistant(
                    tool_use(0, "list_available_datasets", {"query": "sugar"}), stop_reason="tool_use"
                )[1:],
            ]
        ],
        standard_max_run_tokens=1_000,
    )
    events = ask(client, new_session(client), "Byudjet")
    failed = of(events, "run.failed")[0]
    assert failed["error_category"] == "budget_exceeded" and len(fake.requests) == 1
    row = _run_row(engine, failed["run_id"])
    assert row.status == "failed" and row.error_category == "budget_exceeded" and row.input_tokens == 5_000


def test_wall_clock_timeout_ends_the_run(client, users, engine, scripted) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    scripted([FakeStream(assistant(text(0, "...")), hang_at=2, hang_s=30)], standard_timeout_s=0.5)
    events = ask(client, new_session(client), "Sekin javob")
    failed = of(events, "run.failed")[0]
    assert failed["error_category"] == "timeout"
    assert _run_row(engine, failed["run_id"]).error_category == "timeout"


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (api_error(anthropic.AuthenticationError, 401, "authentication_error"), "provider_auth"),
        (api_error(anthropic.RateLimitError, 429, "rate_limit_error"), "provider_rate_limited"),
        (api_error(anthropic.NotFoundError, 404, "not_found_error"), "model_not_found"),
        (api_error(anthropic.InternalServerError, 529, "overloaded_error"), "provider_unavailable"),
    ],
)
def test_provider_errors_end_with_a_category(client, users, engine, scripted, error, category) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    scripted([error])
    events = ask(client, new_session(client), "Xato")
    failed = of(events, "run.failed")[0]
    assert failed["error_category"] == category and failed["message_uz"]
    row = _run_row(engine, failed["run_id"])
    assert row.status == "failed" and row.error_category == category and row.finished_at is not None


def test_refusal_is_a_failure_not_an_answer(client, users, engine, scripted) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    scripted([assistant(text(0, "Bunga javob bera olmayman."), stop_reason="refusal")])
    events = ask(client, new_session(client), "Rad etish")
    failed = of(events, "run.failed")[0]
    assert failed["error_category"] == "refusal" and of(events, "block") == []
    assert _run_row(engine, failed["run_id"]).error_category == "refusal"  # a category since migration 0005
    assert error_category("context_window") == "context_window" and error_category("unheard_of") == "internal"


def test_cancel_stops_the_provider_stream(client, users, engine, scripted) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])

    def cancel_then_hang(_params: dict[str, Any]) -> FakeStream:
        for run_id in list(runner._ACTIVE):
            runner.cancel_active(run_id, "user")
        return FakeStream(assistant(text(0, "...")), hang_at=1, hang_s=30)

    fake = scripted(
        [
            assistant(tool_use(0, "list_available_datasets", {"query": "sugar"}), stop_reason="tool_use"),
            cancel_then_hang,
        ]
    )
    events = ask(client, new_session(client), "To‘xtatish")
    cancelled = of(events, "run.cancelled")[0]
    assert cancelled["reason"] == "user" and kinds(events)[-1] == "run.cancelled"
    row = _run_row(engine, cancelled["run_id"])
    assert row.status == "cancelled" and row.cancel_reason == "user"
    assert fake.streams[-1].closed or len(fake.streams) == 1


def test_client_disconnect_cancels_the_run(engine, users, analyst_snapshot) -> None:  # type: ignore[no-untyped-def]
    owner = users.create(["analyst"])
    with engine.begin() as conn:
        owner_id = str(conn.execute(select(iam.users.c.id).where(iam.users.c.username == owner)).scalar_one())
        session = store.create_session(conn, owner_id, None, SessionState())
        _u, turn_id, run_id = store.start_turn(
            conn,
            owner_id=owner_id,
            session_id=str(session.id),
            question="Uzilish",
            mode="standard",
            model="claude-sonnet-5-5",
            context={},
            state=SessionState(),
            snapshot_id=None,
            request_id=None,
        )
    fake = FakeAnthropic([FakeStream(assistant(text(0, "...")), hang_at=1, hang_s=30)])
    inp = RunInput(
        owner_id=owner_id,
        owner_ref="ana_test",
        permissions=frozenset({"ai.use", "market.read"}),
        session_id=str(session.id),
        run_id=run_id,
        assistant_turn_id=turn_id,
        question="Uzilish",
        mode="standard",
        selection=None,
        state=SessionState(),
        history_text="",
        snapshot_id=None,
        snapshot_path=None,
        snapshot_info={},
        session_run_ids=[run_id],
    )

    async def go() -> list[str]:
        run = AnalystRun(inp, cfg=analyst_config(max_provider_retries=0), engine=engine, client=fake)
        seen = []
        events = run.events()
        async for event in events:
            seen.append(event.type)
            if event.type == "run.started":
                await asyncio.sleep(0.05)
                break
        await events.aclose()  # type: ignore[attr-defined]
        return seen

    assert asyncio.run(go()) == ["run.started"]
    row = _run_row(engine, run_id)
    assert row.status == "cancelled" and row.cancel_reason == "client_disconnected"
    assert run_id not in runner._ACTIVE


def test_concurrent_runs_share_the_daily_budget(engine, users, analyst_snapshot) -> None:  # type: ignore[no-untyped-def]
    """Each run re-reads the day's usage before every model request, so parallel runs cannot each spend the whole
    budget: without that, two runs here would spend 2 x 1200 tokens of a 1000-token day."""
    owner = users.create(["analyst"])
    with engine.begin() as conn:
        owner_id = str(conn.execute(select(iam.users.c.id).where(iam.users.c.username == owner)).scalar_one())

    def run_input(question: str) -> RunInput:
        with engine.begin() as conn:
            session = store.create_session(conn, owner_id, None, SessionState())
            _u, turn_id, run_id = store.start_turn(
                conn,
                owner_id=owner_id,
                session_id=str(session.id),
                question=question,
                mode="standard",
                model="claude-sonnet-5-5",
                context={},
                state=SessionState(),
                snapshot_id=None,
                request_id=None,
            )
        return RunInput(
            owner_id=owner_id,
            owner_ref="ana_test",
            permissions=frozenset({"ai.use", "market.read"}),
            session_id=str(session.id),
            run_id=run_id,
            assistant_turn_id=turn_id,
            question=question,
            mode="standard",
            selection=None,
            state=SessionState(),
            history_text="",
            snapshot_id=None,
            snapshot_path=None,
            snapshot_info={},
            session_run_ids=[run_id],
        )

    def script() -> FakeAnthropic:  # 400 budget tokens per request, five rounds before the answer would end
        rounds = [
            assistant(
                tool_use(0, "emit_block", LIMITATION, tool_id=f"b{i}"),
                stop_reason="tool_use",
                input_tokens=300,
                output_tokens=100,
            )
            for i in range(5)
        ]
        return FakeAnthropic([*rounds, assistant(text(0, ""), input_tokens=300, output_tokens=100)])

    cfg = analyst_config(max_provider_retries=0, daily_token_budget=1000)

    async def consume(inp: RunInput) -> dict[str, Any]:
        last: dict[str, Any] = {}
        async for event in AnalystRun(inp, cfg=cfg, engine=engine, client=script()).events():
            last = event.model_dump(mode="json")
        return last

    async def both() -> list[dict[str, Any]]:
        return list(await asyncio.gather(consume(run_input("Birinchi")), consume(run_input("Ikkinchi"))))

    finals = asyncio.run(both())
    assert [f["type"] for f in finals] == ["run.failed", "run.failed"]
    assert {f["error_category"] for f in finals} == {"budget_exceeded"}
    with engine.connect() as conn:
        spent = store.used_tokens(conn, owner_id, tashkent_today())
    assert spent <= 1000 + 2 * 400  # at most one request in flight per run past the limit
