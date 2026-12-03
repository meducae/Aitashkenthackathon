"""The run loop's directive 09 §14 optimizations, each with the behaviour it must keep:

* per-snapshot caches: a result keyed on the snapshot file's version, bounded; an availability check asked once per
  snapshot, except a False answer, which is asked again;
* a snapshot-pure tool computed once per snapshot, stored again under every run that asks (new result ids);
* a turn's analytical calls run concurrently and answer the model in its order;
* a timed-out call interrupts its own queries only;
* a cancel recorded by another process reaches the run while a query runs and interrupts it;
* no model call after the answer's closing blocks, but one after a rejected block or an answer without evidence."""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import duckdb
import pytest
from analyst_fakes import assistant, text, tool_use
from analyst_helpers import ask, kinds, new_session, of
from sqlalchemy import select

from xray.contracts.results import AnalyticResult, ResultTable
from xray.db.schema import ai
from xray.modules.analyst import runner, store, tools
from xray.modules.analyst.cache import ResultCache, per_snapshot, snapshot_version
from xray.modules.analyst.replay import result_ids
from xray.modules.analyst.tools import SNAPSHOT_PURE_TOOLS, ToolEnv, ToolUnavailable

pytestmark = pytest.mark.usefixtures("analyst_snapshot")

SERIES = {"dataset_id": "fixture_uzex_daily", "product_key": "sugar~fx000003", "price_type": "range"}
FACTOR = {"factor_id": "usd_uzs", "dataset_id": "fixture_registry", "freq": "month"}
LONG_QUERY = "SELECT count(*) FROM range(10000000000000) t(i) WHERE i % 7 = 3"  # runs until interrupted
LIMITATION = {"block": {"type": "limitation", "text": "Ma’lumot yetarli emas.", "severity": "material"}}


def evidence_of_last(params: dict[str, Any]) -> list[dict[str, Any]]:
    """A closing evidence block citing the last result the model was shown."""
    block = {"block": {"type": "evidence", "title": "Manba", "refs": [{"result_id": result_ids(params)[-1]}]}}
    return assistant(tool_use(0, "emit_block", block), stop_reason="tool_use")


def fake_result(rows: int) -> AnalyticResult:
    return AnalyticResult.model_construct(
        tables=[ResultTable.model_construct(rows=[[i] for i in range(rows)])]
    )


# ------------------------------------------------------------------------------------------- caches


def test_the_result_cache_keys_on_the_snapshot_file_and_stays_bounded(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.duckdb"
    path.write_bytes(b"x")
    v1 = snapshot_version("snp_a", str(path))
    assert v1 is not None and v1 == snapshot_version("snp_a", str(path))
    assert snapshot_version(None, str(path)) is None
    assert snapshot_version("snp_a", str(tmp_path / "missing.duckdb")) is None
    path.write_bytes(b"xy")  # rebuilt in place: another version
    v2 = snapshot_version("snp_a", str(path))
    assert v2 is not None and v2 != v1

    cache = ResultCache(max_entries=2, max_rows=10, max_entry_rows=6)
    key = cache.key("tool", v1, {"b": 1, "a": [1, 2]})
    assert key == cache.key("tool", v1, {"a": [1, 2], "b": 1})  # canonical arguments
    three = [fake_result(3)]
    assert cache.put(key, three) and cache.get(key) == three
    assert cache.get(cache.key("tool", v2, {"a": [1, 2], "b": 1})) is None  # the same call on a rebuilt file
    assert cache.get(cache.key("other_tool", v1, {"a": [1, 2], "b": 1})) is None
    assert not cache.put(cache.key("tool", v1, {"n": 0}), [fake_result(7)])  # over one entry's cap: not kept
    cache.put(cache.key("tool", v1, {"n": 1}), [fake_result(3)])
    cache.put(cache.key("tool", v1, {"n": 2}), [fake_result(3)])
    assert len(cache) == 2 and cache.get(key) is None  # least recently used, dropped by count
    cache.put(cache.key("tool", v1, {"n": 3}), [fake_result(6)])  # 3 + 3 + 6 rows > 10: the oldest goes
    assert len(cache) == 2 and cache.get(cache.key("tool", v1, {"n": 1})) is None
    assert cache.get(cache.key("tool", v1, {"n": 2})) is not None and cache.get(
        cache.key("tool", v1, {"n": 3})
    )


def test_an_availability_check_is_asked_once_per_snapshot_unless_it_said_no(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.duckdb"
    path.write_bytes(b"x")
    version: list[Any] = [snapshot_version("snp_b", str(path))]
    answers = iter([False, True, True, True])
    asked: list[bool] = []

    @per_snapshot(lambda ctx: version[0])
    def check(ctx: Any) -> bool:
        asked.append(answer := next(answers))
        return answer

    assert check(None) is False and check(None) is True  # a False answer is asked again
    assert check(None) is True and len(asked) == 2  # a True answer is kept for the snapshot
    path.write_bytes(b"xy")
    version[0] = snapshot_version("snp_b", str(path))
    assert check(None) is True and len(asked) == 3  # a new snapshot file is asked again
    version[0] = None
    assert check(None) is True and len(asked) == 4  # no version: asked every time


def test_only_tools_without_postgres_or_user_reads_are_cached() -> None:
    names = {spec.name for spec, _ in tools.all_tools()}
    assert names >= SNAPSHOT_PURE_TOOLS
    for impure in (
        "get_uzex_daily_monitoring",  # surveillance rules and base rates come from Postgres
        "get_regulatory_product_registry",
        "list_simulation_runs",
        "get_simulation_results",
        "get_market_dna_profile",
        "simulate_price_scenario",  # the active parameter set comes from Postgres
        "analyze_price_synchronization",  # verified ownership links come from Postgres
    ):
        assert impure not in SNAPSHOT_PURE_TOOLS


@pytest.mark.parametrize(("result_cache", "computed"), [(True, 1), (False, 2)])
def test_a_snapshot_pure_result_is_computed_once_and_stored_per_run(  # type: ignore[no-untyped-def]
    client, users, engine, scripted, monkeypatch, result_cache: bool, computed: int
) -> None:
    calls: list[Any] = []
    catalog = tools._catalog

    def counted(ctx: Any, req: Any) -> Any:
        calls.append(req)
        return catalog(ctx, req)

    monkeypatch.setattr(tools, "_catalog", counted)
    turn = [
        assistant(tool_use(0, "list_available_datasets", {"query": "sugar"}), stop_reason="tool_use"),
        evidence_of_last,
    ]
    scripted(turn + turn, result_cache=result_cache)
    users.login(client, ["analyst"])
    first = ask(client, new_session(client), "Shakar")
    second = ask(client, new_session(client), "Shakar")
    assert kinds(first)[-1] == kinds(second)[-1] == "run.finished"
    assert len(calls) == computed
    ids = [of(events, "tool.finished")[0]["result_ids"] for events in (first, second)]
    assert ids[0] and len(ids[0]) == len(ids[1]) and not set(ids[0]) & set(ids[1])  # stored again, new ids
    table = ai.analysis_results
    with engine.connect() as conn:
        stored = [
            conn.execute(
                select(table.c.run_id, table.c.rows, table.c.facts).where(table.c.id == uuid.UUID(i[0]))
            ).one()
            for i in ids
        ]
    assert stored[0].run_id != stored[1].run_id
    assert (stored[0].rows, stored[0].facts) == (stored[1].rows, stored[1].facts)


# ------------------------------------------------------------------------------------------- concurrency


def test_a_turns_calls_run_concurrently_and_answer_in_order(client, users, scripted, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from xray.modules.observations import service as observations

    series = observations.series
    barrier = threading.Barrier(3, timeout=15)

    def together(con: Any, snapshot_id: str, req: Any) -> Any:
        barrier.wait()  # every call waits for the other two: calls made one after another break the barrier
        return series(con, snapshot_id, req)

    monkeypatch.setattr(observations, "series", together)
    calls = [
        tool_use(i, "get_observed_price_series", {**SERIES, "freq": freq}, tool_id=f"toolu_{freq}")
        for i, freq in enumerate(("day", "week", "month"))
    ]
    fake = scripted([assistant(*calls, stop_reason="tool_use"), evidence_of_last])
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Shakar")
    assert kinds(events)[-1] == "run.finished"
    started, finished = of(events, "tool.started"), of(events, "tool.finished")
    assert [e["seq"] for e in started] == [1, 2, 3]
    assert all(e["status"] == "succeeded" for e in finished)
    answers = fake.requests[1]["messages"][-1]["content"]
    assert [a["tool_use_id"] for a in answers] == ["toolu_day", "toolu_week", "toolu_month"]
    for answer, done in zip(answers, sorted(finished, key=lambda e: e["seq"]), strict=True):
        assert done["result_ids"][0] in answer["content"]  # each answer is its own call's result
    assert len(fake.requests) == 2  # the evidence turn closed the answer


def test_a_timed_out_call_interrupts_only_its_own_queries(tmp_path: Path, engine) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "scope.duckdb"
    duckdb.connect(str(path)).close()
    env = ToolEnv(f"snp_scope_{uuid.uuid4().hex[:8]}", str(path), engine)
    outcome: dict[str, str] = {}
    ended = {name: threading.Event() for name in ("short", "long")}

    def query(name: str) -> None:
        try:
            env.duck().execute(LONG_QUERY).fetchall()
            outcome[name] = "finished"
        except duckdb.InterruptException:
            outcome[name] = "interrupted"
        except Exception as exc:  # noqa: BLE001
            outcome[name] = type(exc).__name__
        finally:
            ended[name].set()

    async def call(name: str, timeout: float) -> int:
        with env.call_scope() as cursors:  # as runner._outputs does
            try:
                await asyncio.wait_for(asyncio.to_thread(query, name), timeout=timeout)
            except TimeoutError:
                env.interrupt(cursors)
            return len(cursors)

    async def scenario() -> None:
        sibling = asyncio.create_task(call("long", 60))
        assert await call("short", 1.0) == 1
        assert await asyncio.to_thread(ended["short"].wait, 10) and outcome["short"] == "interrupted"
        await asyncio.sleep(0.3)
        assert not ended["long"].is_set()  # the sibling's query still runs
        env.interrupt()  # the run's end interrupts everything
        assert await sibling == 1 and outcome["long"] == "interrupted"

    try:
        asyncio.run(scenario())
        with env.call_scope() as fresh:
            fresh.interrupted = True
            with pytest.raises(ToolUnavailable, match="to‘xtatildi"):
                env.duck()  # an interrupted call opens no new query
        with pytest.raises(ToolUnavailable, match="to‘xtatildi"):
            env.duck()  # nor does a run that interrupted everything
    finally:
        env.close()


def test_a_timeout_leaves_a_concurrent_call_running(client, users, scripted, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from xray.modules.observations import service as observations

    def long_query(con: Any, snapshot_id: str, req: Any) -> Any:
        con.execute(LONG_QUERY).fetchall()
        raise AssertionError("the query was not interrupted")

    monkeypatch.setattr(observations, "series", long_query)
    monkeypatch.setattr(observations, "factors", long_query)
    timeouts = {"get_observed_price_series": 0.3, "get_economic_factor_series": 2.5}
    spec = tools._spec

    def short_timeouts(name: str, *args: Any, **kwargs: Any) -> Any:
        if name in timeouts:
            kwargs["timeout_s"] = timeouts[name]
        return spec(name, *args, **kwargs)

    monkeypatch.setattr(tools, "_spec", short_timeouts)
    calls = assistant(
        tool_use(0, "get_observed_price_series", {**SERIES, "freq": "week"}),
        tool_use(1, "get_economic_factor_series", FACTOR),
        stop_reason="tool_use",
    )
    scripted(
        [
            calls,
            assistant(tool_use(0, "emit_block", LIMITATION), stop_reason="tool_use"),
            assistant(text(0, ".")),
        ]
    )
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Shakar")
    assert kinds(events)[-1] == "run.finished"
    finished = {e["tool"]: e for e in of(events, "tool.finished")}
    # The series timed out at 0.3 s; the factor query was not interrupted with it (it would have failed then) and
    # ran to its own timeout.
    assert finished["get_observed_price_series"]["status"] == "timeout"
    assert finished["get_economic_factor_series"]["status"] == "timeout"
    assert finished["get_economic_factor_series"]["duration_ms"] >= 2400


# ------------------------------------------------------------------------------------------- cancellation


def test_a_cancel_recorded_elsewhere_interrupts_the_running_query(  # type: ignore[no-untyped-def]
    client, users, engine, scripted, monkeypatch
) -> None:
    from xray.modules.observations import service as observations

    outcome: dict[str, Any] = {}
    ended = threading.Event()

    def cancelled_while_running(con: Any, snapshot_id: str, req: Any) -> Any:
        (run_id,) = list(runner._ACTIVE)
        with (
            engine.begin() as conn
        ):  # what POST /runs/{id}/cancel does in another worker: no cancel_active here
            owner = conn.execute(
                select(ai.analysis_runs.c.owner_id).where(ai.analysis_runs.c.id == uuid.UUID(run_id))
            ).scalar_one()
            store.request_cancel(conn, str(owner), run_id, "user")
        started = time.monotonic()
        try:
            con.execute(LONG_QUERY).fetchall()
            outcome["query"] = "finished"
        except duckdb.InterruptException:
            outcome["query"] = "interrupted"
        finally:
            outcome["seconds"] = time.monotonic() - started
            ended.set()
        raise AssertionError("the run should be gone")

    monkeypatch.setattr(observations, "series", cancelled_while_running)
    fake = scripted(
        [
            assistant(
                tool_use(0, "get_observed_price_series", {**SERIES, "freq": "week"}), stop_reason="tool_use"
            )
        ],
        cancel_poll_s=0.1,
    )
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Shakar")
    cancelled = of(events, "run.cancelled")[0]
    assert cancelled["reason"] == "user" and kinds(events)[-1] == "run.cancelled"
    assert ended.wait(15) and outcome["query"] == "interrupted" and outcome["seconds"] < 5
    with engine.connect() as conn:
        row = conn.execute(
            select(ai.tool_calls.c.status).where(ai.tool_calls.c.run_id == uuid.UUID(cancelled["run_id"]))
        ).one()
    assert row.status == "cancelled" and len(fake.requests) == 1


# ------------------------------------------------------------------------------------------- closing turn


def test_a_rejected_closing_block_gets_another_model_call(client, users, scripted) -> None:  # type: ignore[no-untyped-def]
    wrong = {"block": {"type": "evidence", "title": "Manba", "refs": [{"result_id": str(uuid.uuid4())}]}}
    fake = scripted(
        [
            assistant(tool_use(0, "list_available_datasets", {"query": "sugar"}), stop_reason="tool_use"),
            assistant(tool_use(0, "emit_block", wrong), stop_reason="tool_use"),
            evidence_of_last,
        ]
    )
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Shakar")
    assert kinds(events)[-1] == "run.finished" and len(of(events, "block")) == 1
    assert len(fake.requests) == 3


def test_an_answer_without_evidence_still_ends_with_the_model(client, users, scripted) -> None:  # type: ignore[no-untyped-def]
    fake = scripted(
        [
            assistant(tool_use(0, "emit_block", LIMITATION), stop_reason="tool_use"),
            assistant(text(0, "Tayyor.")),
        ]
    )
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Salom")
    assert kinds(events)[-1] == "run.finished" and len(fake.requests) == 2
