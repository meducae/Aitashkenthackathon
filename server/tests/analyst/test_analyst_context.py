"""Contextual access (directive 11 §17): a view's selection, named with the terminal state keys, is resolved by the
server against the snapshot before any model sees it, and refused when it does not resolve.

The snapshot here is the fixture snapshot plus a few copied observations placed in a district with its SOATO
evidence, one SOATO code the data links to two regions (never guessed), and a demo dataset (decision 53)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from datetime import date
from typing import Any

import duckdb
import pytest
from analyst_fakes import assistant, text, tool_use
from analyst_helpers import BASE, SNAPSHOT_ID, ask, kinds, new_session
from pydantic import ValidationError

from xray.contracts.analyst import AnalystContext
from xray.core.errors import NotFound, UnprocessableData
from xray.modules.analyst.context import QUESTIONS_UZ, prompt_view, resolve
from xray.warehouse.testing import build_fixture_snapshot

SUGAR = "sugar~fx000003"
CEMENT, FLOUR, SELLER = "cement~fx000001", "flour~fx000002", "900000001"  # the fixture registry's (demo here)
MIROBOD = "1726273"
AMBIGUOUS = "1703999"
LIMITATION = {"block": {"type": "limitation", "text": "Ma’lumot yetarli emas.", "severity": "material"}}


@pytest.fixture(scope="module")
def con(tmp_path_factory: pytest.TempPathFactory) -> Iterator[duckdb.DuckDBPyConnection]:
    path = tmp_path_factory.mktemp("analyst_context") / "context.duckdb"
    build_fixture_snapshot(path)
    with duckdb.connect(str(path)) as w:
        w.execute(
            "INSERT OR IGNORE INTO norm.regions VALUES ('toshkent_shahri', 'Toshkent shahri', 'Ташкент', "
            "'Тошкент шаҳри', 'UZ-TK'), ('andijon', 'Andijon viloyati', 'Андижан', 'Андижон вилояти', 'UZ-AN')"
        )
        for prefix, region, district in (
            ("ctx-a-", "toshkent_shahri", "Mirobod tumani"),
            ("ctx-b-", "andijon", "Andijon tumani"),
            ("ctx-c-", "toshkent_shahri", "Yashnobod tumani"),
        ):
            w.execute(
                "INSERT INTO obs.price_observations SELECT * REPLACE (? || observation_id AS observation_id, "
                "? AS region_id, ? AS district) FROM obs.price_observations WHERE dataset_id = 'fixture_uzex_daily' "
                "ORDER BY observation_id LIMIT 3",
                [prefix, region, district],
            )
        soato = {"ctx-a-": MIROBOD, "ctx-b-": AMBIGUOUS, "ctx-c-": AMBIGUOUS}
        for prefix, code in soato.items():
            w.execute(
                "INSERT INTO obs.observation_evidence (dataset_id, observation_id, soato) SELECT dataset_id, "
                "observation_id, ? FROM obs.price_observations WHERE observation_id LIKE ? || '%'",
                [code, prefix],
            )
        w.execute("INSERT INTO meta.dataset_demo VALUES ('fixture_registry', 'test', '1', '0')")
    with duckdb.connect(str(path), read_only=True) as r:
        yield r


def context(**values: Any) -> AnalystContext:
    return AnalystContext.model_validate(values)


def items(resolved: Any) -> dict[str, str]:
    return {i.key: i.value for i in resolved.items}


def test_a_product_resolves_to_its_labels_source_class_and_a_period_ending_at_its_data(
    con: duckdb.DuckDBPyConnection,
) -> None:
    last, spec_label, unit = con.execute(
        "SELECT max(obs_date), any_value(spec_label), any_value(price_unit_label) FROM obs.price_observations "
        "WHERE product_key = ? AND eligible",
        [SUGAR],
    ).fetchone()  # type: ignore[misc]
    resolved = resolve(context(kind="product", product_key=SUGAR, range="1M"), con=con, pg=None)
    assert resolved.context.dataset_id == "fixture_uzex_daily"  # one source observes it
    assert resolved.context.date_to == last and resolved.context.range is None
    assert resolved.context.date_from is not None
    assert (
        28 <= (last - resolved.context.date_from).days <= 31
    )  # one calendar month before its last observation
    assert items(resolved)["product_key"] == spec_label and items(resolved)["unit"] == unit
    assert (
        resolved.data_class == "synthetic_evaluation" and resolved.data_class_label_uz == "Sintetik baholash"
    )
    assert resolved.demo is False and resolved.questions == QUESTIONS_UZ["product"]
    explicit = resolve(
        context(kind="price_movement", product_key=SUGAR, range="1Y", date_from="2025-01-06"),
        con=con,
        pg=None,
    )
    assert (explicit.context.date_from, explicit.context.date_to) == (
        date(2025, 1, 6),
        None,
    )  # dates override


def test_what_does_not_resolve_is_refused_with_the_reason(con: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(NotFound, match="Mahsulot kaliti"):
        resolve(context(kind="product", product_key="sugar~00000000"), con=con, pg=None)
    with pytest.raises(NotFound, match="narx turi yo‘q"):
        resolve(context(kind="product", product_key=SUGAR, price_type="retail_shelf"), con=con, pg=None)
    with pytest.raises(NotFound, match="Mahsulot kaliti"):
        resolve(context(kind="product", product_key=SUGAR, dataset_id="fixture_registry"), con=con, pg=None)
    with pytest.raises(NotFound, match="to‘plami topilmadi"):
        resolve(context(kind="product", product_key=SUGAR, dataset_id="yoq"), con=con, pg=None)
    with pytest.raises(NotFound, match="Birlik"):
        resolve(context(kind="dna_profile", entity="yoq-birlik"), con=con, pg=None)
    with pytest.raises(UnprocessableData, match="entity") as missing:
        resolve(context(kind="increase_episode", event="episode:k1", product_key=SUGAR), con=con, pg=None)
    assert missing.value.extra["missing"] == ["entity"]
    with pytest.raises(UnprocessableData, match="episode"):
        resolve(
            context(kind="increase_episode", event="signal:k1", entity="E1", product_key=SUGAR),
            con=con,
            pg=None,
        )
    with pytest.raises(UnprocessableData, match="region"):
        resolve(context(kind="region"), con=con, pg=None)


def test_the_context_itself_is_strict() -> None:
    for bad in (
        {"kind": "region", "region": "17"},  # a SOATO region code has four digits
        {"kind": "region", "district": "1726"},
        {"kind": "product", "product_key": "shakar; DROP"},
        {"kind": "product", "product_key": SUGAR, "note": "matn"},  # no free text
        {"kind": "increase_episode", "event": "drop:1"},
        {"kind": "chat"},
    ):
        with pytest.raises(ValidationError):
            AnalystContext.model_validate(bad)


def test_a_district_code_resolves_through_its_observations_and_sets_its_region(
    con: duckdb.DuckDBPyConnection,
) -> None:
    (city,) = con.execute("SELECT name_uz FROM norm.regions WHERE region_id = 'toshkent_shahri'").fetchone()  # type: ignore[misc]
    resolved = resolve(context(kind="region", district=MIROBOD), con=con, pg=None)
    assert resolved.context.region == "1726" and resolved.context.district == MIROBOD
    assert items(resolved) == {"region": city, "district": "Mirobod tumani"}
    assert resolved.title_uz == f"Hudud · {city} · Mirobod tumani"
    assert resolved.tool_args == {
        "region_id": "toshkent_shahri"
    }  # the tools' region slug, never the SOATO code
    region = resolve(context(kind="region", region="1726"), con=con, pg=None)
    assert items(region) == {"region": city}
    with pytest.raises(NotFound, match="SOATO"):
        resolve(context(kind="region", district="1726999"), con=con, pg=None)  # no observation carries it
    with pytest.raises(NotFound, match="SOATO"):
        resolve(context(kind="region", district=AMBIGUOUS), con=con, pg=None)  # two regions: never guessed


def test_a_demo_dataset_is_flagged(con: duckdb.DuckDBPyConnection) -> None:
    resolved = resolve(
        context(kind="product", product_key=SUGAR, dataset_id="fixture_uzex_daily"), con=con, pg=None
    )
    assert resolved.demo is False
    entity = con.execute(
        "SELECT entity_id FROM obs.entities WHERE dataset_id = 'fixture_registry' LIMIT 1"
    ).fetchone()
    if entity is None:
        pytest.skip("the fixture registry lists no entities")
    demo = resolve(
        context(kind="dna_profile", entity=entity[0], dataset_id="fixture_registry"), con=con, pg=None
    )
    assert demo.demo is True and prompt_view(demo)["demo"] is True


def test_a_simulation_run_resolves_through_the_simulation_module(engine, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from xray.modules.simulation import runs

    with engine.connect() as pg:
        with pytest.raises(NotFound):
            resolve(context(kind="simulation_run", run=str(uuid.uuid4())), con=None, pg=pg)
        with pytest.raises(NotFound):
            resolve(context(kind="simulation_run", run="not-a-uuid"), con=None, pg=pg)
    row = {"role": "baseline", "status": "succeeded", "horizon_days": 30}
    monkeypatch.setattr(runs, "get_run_row", lambda conn, run_id: row)
    run = str(uuid.uuid4())
    resolved = resolve(context(kind="simulation_run", run=run), con=None, pg=object())  # type: ignore[arg-type]
    assert items(resolved)["run"] == "baseline · succeeded · 30 kun"
    assert resolved.tool_args == {"baseline_run_id": run}
    assert resolved.data_class == "simulation_output"


@pytest.fixture()
def stored_events(engine, analyst_snapshot) -> dict[str, str]:  # type: ignore[no-untyped-def]
    """One stored increase episode (registry seller, cement) and one stored signal (sugar), as surveillance keeps them."""
    from xray.db.schema import ana

    run_id, episode_id = uuid.uuid4(), uuid.uuid4()
    episode_key, signal_key = uuid.uuid4().hex, uuid.uuid4().hex
    with engine.begin() as conn:
        conn.execute(
            ana.screening_runs.insert().values(
                id=run_id,
                snapshot_id=SNAPSHOT_ID,
                method_id="test_engine",
                method_version="1",
                dataset_id="fixture_registry",
                params={},
                status="succeeded",
            )
        )
        conn.execute(
            ana.price_episodes.insert().values(
                id=episode_id,
                run_id=run_id,
                episode_key=episode_key,
                dataset_id="fixture_registry",
                data_class="synthetic_evaluation",
                series_key="test",
                entity_id=SELLER,
                product_key=CEMENT,
                price_type="executed",
                mode="strict",
                before_date=date(2025, 1, 6),
                start_date=date(2025, 1, 7),
                end_date=date(2025, 1, 20),
                before_price=100,
                end_price=110,
                cumulative_pct=10.0,
                increases=2,
                observed_days=5,
                calendar_days=14,
                missing_trading_days=0,
                status="closed",
                rule_version="test",
                evidence_refs={},
            )
        )
        conn.execute(
            ana.signals.insert().values(
                id=uuid.uuid4(),
                run_id=run_id,
                signal_key=signal_key,
                kind="sudden_price_increase",
                dataset_id="fixture_uzex_daily",
                provenance="synthetic_evaluation",
                product_key=SUGAR,
                region_id=None,
                period_start=date(2025, 2, 3),
                period_end=date(2025, 2, 7),
                title="Sinov signali",
                metrics={"observed": {}, "threshold": {}},
                entities=[],
                priority_tier="medium",
                priority_components={},
                reliability={},
                alternatives=[],
                evidence_refs={"observation_ids": []},
            )
        )
    return {"episode_id": str(episode_id), "episode_key": episode_key, "signal_key": signal_key}


def test_a_selected_event_is_checked_against_its_stored_record(
    con: duckdb.DuckDBPyConnection,
    engine,
    stored_events: dict[str, str],  # type: ignore[no-untyped-def]
) -> None:
    episode = {"kind": "increase_episode", "entity": SELLER, "product_key": CEMENT}
    with engine.connect() as pg:
        for ref in (stored_events["episode_id"], stored_events["episode_key"]):  # stored id or stable key
            resolved = resolve(context(**episode, event=f"episode:{ref}"), con=con, pg=pg)
            assert items(resolved)["event"] == "2025-01-06 – 2025-01-20"
            assert (resolved.context.date_from, resolved.context.date_to) == (
                date(2025, 1, 6),
                date(2025, 1, 20),
            )
            assert resolved.context.dataset_id == "fixture_registry" and resolved.demo is True
            assert resolved.tool_args == {
                "dataset_id": "fixture_registry",
                "product_key": CEMENT,
                "entity_id": SELLER,
                "date_from": "2025-01-06",
                "date_to": "2025-01-20",
            }
        within = resolve(
            context(**episode, event=f"episode:{stored_events['episode_id']}", range="ALL"), con=con, pg=pg
        )
        assert within.context.date_to != date(
            2025, 1, 20
        )  # an explicit range wins over the event's own period

        signal = resolve(
            context(kind="price_movement", product_key=SUGAR, event=f"signal:{stored_events['signal_key']}"),
            con=con,
            pg=pg,
        )
        assert items(signal)["event"] == "Sinov signali"
        assert (signal.context.date_from, signal.context.date_to) == (date(2025, 2, 3), date(2025, 2, 7))

        # an event of another selection is refused, never re-pointed
        with pytest.raises(UnprocessableData, match="product_key"):
            resolve(
                context(**{**episode, "product_key": FLOUR}, event=f"episode:{stored_events['episode_id']}"),
                con=con,
                pg=pg,
            )
        with pytest.raises(UnprocessableData, match="entity_id"):
            resolve(
                context(**{**episode, "entity": "900000002"}, event=f"episode:{stored_events['episode_id']}"),
                con=con,
                pg=pg,
            )
        with pytest.raises(
            UnprocessableData, match="dataset_id"
        ):  # a registry episode in an exchange selection
            resolve(
                context(
                    kind="region",
                    district=MIROBOD,
                    dataset_id="fixture_uzex_daily",
                    event=f"episode:{stored_events['episode_id']}",
                ),
                con=con,
                pg=pg,
            )
        for missing in (
            f"episode:{uuid.uuid4()}",
            f"signal:{uuid.uuid4().hex}",
            f"event:{uuid.uuid4()}",
            "event:k1",
        ):
            with pytest.raises(NotFound, match="hodisa topilmadi"):
                resolve(context(kind="product", product_key=SUGAR, event=missing), con=con, pg=pg)
    with pytest.raises(NotFound, match="hodisa topilmadi"):  # no database to check it against: refused
        resolve(
            context(kind="product", product_key=SUGAR, event=f"signal:{stored_events['signal_key']}"),
            con=con,
            pg=None,
        )


# ------------------------------------------------------------------------------------------- the API


@pytest.mark.usefixtures("analyst_snapshot")
def test_the_endpoint_resolves_or_refuses(client, users) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(f"{BASE}/context", params={"kind": "product", "product_key": SUGAR, "range": "3M"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["dataset_id"] == "fixture_uzex_daily" and body["context"]["date_to"]
    assert body["title_uz"].startswith("Mahsulot · ") and body["questions"]
    assert client.get(f"{BASE}/context", params={"kind": "product", "product_key": "x~1"}).status_code == 404
    assert client.get(f"{BASE}/context", params={"kind": "product"}).status_code == 422
    assert (
        client.get(f"{BASE}/context", params={"kind": "product", "product_key": SUGAR, "q": "x"}).status_code
        == 422
    )


@pytest.mark.usefixtures("analyst_snapshot")
def test_a_question_carries_the_resolved_context_to_the_model(client, users, engine, scripted) -> None:  # type: ignore[no-untyped-def]
    fake = scripted(
        [
            assistant(tool_use(0, "emit_block", LIMITATION), stop_reason="tool_use"),
            assistant(text(0, "Tayyor.")),
        ]
    )
    users.login(client, ["analyst"])
    session = new_session(client)
    events = ask(
        client,
        session,
        "Bu narx harakatini izohlang",
        context={"kind": "price_movement", "product_key": SUGAR},
    )
    assert kinds(events)[-1] == "run.finished"
    first = fake.requests[0]["messages"][0]["content"]
    shown = next(p["text"] for p in first if p["text"].startswith("<analysis_context>"))
    selected = json.loads(shown.removeprefix("<analysis_context>\n").removesuffix("\n</analysis_context>"))[
        "selected_context"
    ]
    assert selected["kind"] == "price_movement"
    assert selected["keys"] == {"dataset_id": "fixture_uzex_daily", "product_key": SUGAR}
    assert selected["tool_args"] == {"dataset_id": "fixture_uzex_daily", "product_key": SUGAR}
    assert selected["labels"]["product_key"] and selected["data_class"] == "synthetic_evaluation"
    turns = client.get(f"{BASE}/sessions/{session}").json()["turns"]
    stored = next(t for t in turns if t["role"] == "user")["context"]["analyst_context"]
    assert stored["context"]["product_key"] == SUGAR and "questions" not in stored


@pytest.mark.usefixtures("analyst_snapshot")
def test_a_context_that_does_not_resolve_starts_no_run(client, users, scripted) -> None:  # type: ignore[no-untyped-def]
    fake = scripted([])
    users.login(client, ["analyst"])
    session = new_session(client)
    resp = client.post(
        f"{BASE}/sessions/{session}/turns",
        json={"text": "Izohlang", "context": {"kind": "price_movement", "product_key": "x~1"}},
    )
    assert resp.status_code == 404 and resp.json()["code"] == "context_not_found"
    assert fake.requests == [] and client.get(f"{BASE}/sessions/{session}").json()["turns"] == []
