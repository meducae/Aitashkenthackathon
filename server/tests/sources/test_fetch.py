"""Live refresh (source.refresh) with a fake HTTP client: the network gate, CBU backfill with checkpoints and contiguous
days, monitoring windows from checkpoints with an exclusive end, configured and register-discovered contract ids only,
robots refusals counted, duplicates as no-ops, one refresh per source at a time, the daily collector's cadence and
failure isolation, and the refresh route."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from sqlalchemy import delete, select, update

from xray.core.errors import Conflict
from xray.core.objectstore import LocalObjectStore
from xray.core.timeutil import tashkent_today, utcnow
from xray.db.schema import src
from xray.modules.regulatory import service as regulatory
from xray.modules.regulatory.cli import reference_dir
from xray.modules.regulatory.reference import read_reference
from xray.modules.sources import catalog, fetch, ingest
from xray.modules.sources.adapters.common import Parsed
from xray.modules.sources.net import FetchFailed, FetchResult, RobotsDisallowed
from xray.settings import get_settings

TODAY = date(2026, 11, 29)


class FakeClient:
    def __init__(self, pages: dict[str, bytes | Exception]) -> None:
        self.pages = pages
        self.requested: list[str] = []

    def get(self, url: str) -> FetchResult:
        import hashlib

        self.requested.append(url)
        page = self.pages.get(url)
        if page is None:
            raise FetchFailed(url, "HTTP 404", 404)
        if isinstance(page, Exception):
            raise page
        return FetchResult(url, url, 200, page, None, utcnow(), hashlib.sha256(page).hexdigest(), 1)


def _cbu(day: date, rate: str = "12650.50", stated: date | None = None) -> bytes:
    stated = stated or day
    item = {"id": 69, "Code": "840", "Ccy": "USD", "CcyNm_EN": "US Dollar", "Nominal": "1", "Rate": rate,
            "Diff": "-1.5", "Date": stated.strftime("%d.%m.%Y")}  # fmt: skip
    return json.dumps([item]).encode()


def _monitoring(rows: list[tuple[str, str, str]]) -> bytes:
    body = "".join(f"<tr><td>{d}</td><td>{lo}</td><td>{hi}</td></tr>" for d, lo, hi in rows)
    return (
        "<html><body><table><tr><th>Savdoga qo'yish sanasi</th><th>Minimal narx</th><th>Maksimal narx</th></tr>"
        "<tr><td>Davr: 01.11.2026 - 30.11.2026 Shartnoma nomi: Shakar TS-2 (Angren Shakar)</td></tr>"
        f"{body}</table></body></html>"
    ).encode()


@pytest.fixture
def live(engine: Any, monkeypatch: Any) -> Iterator[Any]:
    settings = get_settings().model_copy(update={"allow_network_sources": True})
    monkeypatch.setattr(fetch, "get_settings", lambda: settings)
    touched = fetch.DAILY_SOURCES
    with engine.begin() as conn:
        ingest.seed_sources(conn)
        rows = conn.execute(
            select(src.sources.c.id, src.sources.c.config).where(src.sources.c.id.in_(touched))
        )
        saved = {r.id: r.config for r in rows}
        conn.execute(delete(src.checkpoints).where(src.checkpoints.c.source_id.in_(touched)))
    yield engine
    # The fetched test files would otherwise enter later snapshots of this test database.
    with engine.begin() as conn:
        ids = [
            r[0]
            for r in conn.execute(
                select(src.source_files.c.id).where(
                    src.source_files.c.source_id.in_(touched), src.source_files.c.origin == "fetch"
                )
            )
        ]
        conn.execute(delete(src.ingestion_errors).where(src.ingestion_errors.c.source_file_id.in_(ids)))
        conn.execute(delete(src.source_files).where(src.source_files.c.id.in_(ids)))
        conn.execute(delete(src.checkpoints).where(src.checkpoints.c.source_id.in_(touched)))
        for source_id, config in saved.items():
            conn.execute(update(src.sources).where(src.sources.c.id == source_id).values(config=config))


def _register(rows: list[tuple[str, str, str, str]]) -> bytes:
    """A /Trade/List page as uzex.uz serves it: (deal date dd/mm/yyyy, contract no, grade, unit) per deal."""
    head = "".join(f'<th class="col">{h}</th>' for h in fetch_deals_header())
    body = "".join(
        f"<tr><td>{d} 00:00:00</td><td>0</td><td>1000.0000</td><td>{cid}</td><td>{name}</td><td>1</td>"
        f"<td>{unit}</td><td>внутренний</td><td></td></tr>"
        for d, cid, name, unit in rows
    )
    return f"<html><body><table><tr>{head}</tr>{body}</table></body></html>".encode()


def fetch_deals_header() -> tuple[str, ...]:
    from xray.modules.sources.adapters.uzex import DEALS_HEADER

    return DEALS_HEADER


def _configure(engine: Any, source_id: str, **config: Any) -> None:
    with engine.begin() as conn:
        current = (
            conn.execute(select(src.sources.c.config).where(src.sources.c.id == source_id)).scalar() or {}
        )
        conn.execute(
            update(src.sources).where(src.sources.c.id == source_id).values(config={**current, **config})
        )


def _checkpoint(engine: Any, source_id: str) -> dict[str, Any]:
    with engine.connect() as conn:
        return ingest.get_checkpoint(conn, source_id)


def test_network_gate_and_unrefreshable_sources(monkeypatch: Any) -> None:
    off = get_settings().model_copy(update={"allow_network_sources": False})
    monkeypatch.setattr(fetch, "get_settings", lambda: off)
    with pytest.raises(Exception) as exc:
        fetch.check_refreshable("cbu_rates")
    assert getattr(exc.value, "code", None) == "network_disabled"
    for source_id in (
        "narxtahlil_districts",
        "uzex_registry_sample",
        "price_observation_csv",
        "cbu_base_rate",
        "soliq_fiscal",
        "soliq_receipt_check",  # analysts transcribe receipts; the server never opens ofd.soliq.uz
    ):
        with pytest.raises(Exception) as exc:
            fetch.check_refreshable(source_id)
        assert getattr(exc.value, "code", None) == "not_refreshable"


def test_every_catalog_source_is_either_refreshable_or_says_why_not() -> None:
    ids = {s.id for s in catalog.SOURCES}
    assert set(fetch.REFRESHABLE) | set(fetch.NOT_REFRESHABLE) == ids
    assert not set(fetch.REFRESHABLE) & set(fetch.NOT_REFRESHABLE)


def test_cbu_backfill_resumes_from_its_checkpoint(live: Any) -> None:
    _configure(live, "cbu_rates", backfill_from="2026-11-25", max_days_per_run=3)
    days = [date(2026, 11, 25) + timedelta(days=i) for i in range(5)]
    pages: dict[str, bytes | Exception] = {fetch.CBU_JSON.format(day=d.isoformat()): _cbu(d) for d in days}
    pages[fetch.CBU_JSON.format(day="2026-11-29")] = _cbu(
        days[3], stated=days[3]
    )  # a Sunday repeats Saturday's rate

    first = fetch.refresh(live, "cbu_rates", client=FakeClient(pages), today=TODAY)
    assert first["status"] == "succeeded" and first["stats"]["new_files"] == 3
    assert _checkpoint(live, "cbu_rates")["last_date"] == "2026-11-27"

    client = FakeClient(pages)
    second = fetch.refresh(live, "cbu_rates", client=client, today=TODAY)
    assert [u.rsplit("/", 2)[-2] for u in client.requested] == ["2026-11-28", "2026-11-29"]
    assert second["stats"]["new_files"] == 1 and second["stats"]["duplicates"] == 1  # same bytes: a no-op
    assert _checkpoint(live, "cbu_rates")["last_date"] == "2026-11-29"

    third = fetch.refresh(live, "cbu_rates", client=FakeClient(pages), today=TODAY)
    assert third["status"] == "succeeded" and third["stats"]["availability"]["requests"] == 0


def test_cbu_stops_at_the_first_failed_day(live: Any) -> None:
    _configure(live, "cbu_rates", backfill_from="2026-11-25", max_days_per_run=10)
    pages: dict[str, bytes | Exception] = {
        fetch.CBU_JSON.format(day="2026-11-25"): _cbu(date(2026, 11, 25)),
        fetch.CBU_JSON.format(day="2026-11-26"): FetchFailed("x", "HTTP 503", 503),
        fetch.CBU_JSON.format(day="2026-11-27"): _cbu(date(2026, 11, 27)),
    }
    client = FakeClient(pages)
    run = fetch.refresh(live, "cbu_rates", client=client, today=TODAY)
    assert run["status"] == "partially_succeeded" and run["stats"]["stopped_at"].endswith("/2026-11-26/")
    assert len(client.requested) == 2 and _checkpoint(live, "cbu_rates")["last_date"] == "2026-11-25"


def test_a_run_left_running_by_a_stopped_process_is_closed_by_the_next_refresh(live: Any) -> None:
    """2026-12-03 on the VPS: a restart mid-run left an uzex_contracts run "running" for hours. The next refresh holds
    the source's lock, so nothing else of that source is alive: it closes the old run as failed, in Uzbek."""
    _configure(live, "cbu_rates", backfill_from="2026-11-25", max_days_per_run=1)
    with live.begin() as conn:
        stale = ingest.start_run(conn, "cbu_rates", mode="incremental")
    run = fetch.refresh(live, "cbu_rates", client=FakeClient({}), today=TODAY)
    with live.connect() as conn:
        row = conn.execute(select(src.ingestion_runs).where(src.ingestion_runs.c.id == stale)).one()
        running = conn.execute(
            select(src.ingestion_runs.c.id).where(
                src.ingestion_runs.c.source_id == "cbu_rates", src.ingestion_runs.c.status == "running"
            )
        ).all()
    assert (row.status, row.error["type"]) == ("failed", "orphaned") and row.finished_at is not None
    assert "jarayon to‘xtab qolgan" in row.error["message"]
    assert running == [] and run["run_id"] != str(stale)


def test_monitoring_fetches_configured_contracts_from_their_checkpoints(live: Any) -> None:
    _configure(live, "uzex_monitoring", contract_ids=["17065", "../17066", "abc"])
    first_url = fetch.UZEX_MONITORING.format(cid="17065", start="2026-11-01", end="2026-11-30")
    page = _monitoring(
        [("2026.11.26", "12 860 000", "13 000 000"), ("2026.11.27", "12 900 000", "13 050 000")]
    )
    client = FakeClient({first_url: page})
    run = fetch.refresh(live, "uzex_monitoring", client=client, today=TODAY)
    assert client.requested == [first_url]  # only the numeric configured id; the end date is exclusive
    assert run["status"] == "succeeded" and run["stats"]["new_files"] == 1
    assert _checkpoint(live, "uzex_monitoring")["contracts"] == {"17065": "2026-11-27"}

    again_url = fetch.UZEX_MONITORING.format(cid="17065", start="2026-11-20", end="2026-11-30")
    client = FakeClient({again_url: page})
    again = fetch.refresh(live, "uzex_monitoring", client=client, today=TODAY)
    assert client.requested == [again_url] and again["stats"]["duplicates"] == 1  # 7-day overlap, same page


def test_monitoring_never_requests_before_the_open_window() -> None:
    """uzex.uz opens the last 4 weeks only; an old config window_start or a stale checkpoint never widens the request."""
    cursor: dict[str, Any] = {"contracts": {"17065": "2026-08-01", "2374": "2026-11-20"}}
    config = {"contract_ids": ["17065", "2374", "99408009"], "window_start": "2024-01-01"}
    urls = [item.url for item in fetch.plan_monitoring(cursor, config, TODAY)]
    assert urls == [
        fetch.UZEX_MONITORING.format(cid="17065", start="2026-11-01", end="2026-11-30"),  # TODAY - 28
        fetch.UZEX_MONITORING.format(cid="2374", start="2026-11-13", end="2026-11-30"),  # checkpoint - 7
        fetch.UZEX_MONITORING.format(cid="99408009", start="2026-11-01", end="2026-11-30"),
    ]
    assert "window_start" not in next(s for s in catalog.SOURCES if s.id == "uzex_monitoring").config


def test_a_fetched_page_contributes_only_its_open_window(live: Any, monkeypatch: Any) -> None:
    """Rows older than retrieval day - 28 stay in the stored page but are never parsed into observations."""
    monkeypatch.setattr(ingest, "ENFORCE_ENTITLEMENT", True)
    _configure(live, "uzex_monitoring", contract_ids=["17065"])
    received = tashkent_today()
    old, recent = received - timedelta(days=40), received - timedelta(days=3)
    page = _monitoring(
        [
            (old.strftime("%Y.%m.%d"), "12 000 000", "12 100 000"),
            (recent.strftime("%Y.%m.%d"), "12 860 000", "13 000 000"),
        ]
    )
    url = fetch.UZEX_MONITORING.format(cid="17065", start="2026-11-01", end="2026-11-30")
    run = fetch.refresh(live, "uzex_monitoring", client=FakeClient({url: page}), today=TODAY)
    assert run["status"] == "succeeded" and run["stats"]["outside_open_window"] == 2  # its min and max
    assert "pulli obuna" in run["stats"]["outside_open_window_reason"]
    with live.connect() as conn:
        file_ids = conn.execute(
            select(src.ingestion_runs.c.file_ids).where(src.ingestion_runs.c.id == run["run_id"])
        ).scalar_one()
        row = ingest.get_file(conn, file_ids[0])
    parsed = ingest.parse_stored(row, page)
    assert {p.obs_date for p in parsed.prices} == {recent}  # the old row is not an observation
    assert (
        parsed.meta["outside_open_window"] == "2"
        and parsed.meta["open_window_start"] == (received - timedelta(days=28)).isoformat()
    )
    assert row.sha256 == hashlib.sha256(page).hexdigest()  # the stored page itself is untouched


def test_robots_refusal_is_counted_and_fails_the_run(live: Any) -> None:
    _configure(live, "uzex_monitoring", contract_ids=["17065"])
    url = fetch.UZEX_MONITORING.format(cid="17065", start="2026-11-01", end="2026-11-30")
    run = fetch.refresh(live, "uzex_monitoring", client=FakeClient({url: RobotsDisallowed(url)}), today=TODAY)
    assert run["status"] == "failed" and run["stats"]["availability"]["robots_disallowed"] == 1
    assert _checkpoint(live, "uzex_monitoring").get("contracts", {}) == {}


def test_weekly_quotes_take_only_offered_import_periods() -> None:
    html = (
        '<form class="form_load"><select id="ImportId" name="ImportId">'
        '<option value="114" selected="selected">16.11.2026 - 20.11.2026 (Внутренние)</option>'
        '<option value="115">16.11.2026 - 20.11.2026 (Экспортные)</option></select>'
        '<select id="Length"><option value="10">10</option></select></form>'
    )
    assert fetch.import_ids(html) == ["114", "115"]
    cursor: dict[str, Any] = {"imports_done": ["114"]}
    urls = []
    for item in fetch.plan_weekly(cursor, {}, TODAY, lambda: html):
        urls.append(item.url)
        assert item.on_stored is not None
        item.on_stored(
            Parsed(columns=[], encoding="utf-8", rows=100 if len(urls) == 1 else 7)
        )  # a short page ends
    assert urls == [fetch.UZEX_WEEKLY_PAGE.format(iid="115", page=p, length=100) for p in (1, 2)]
    assert cursor["imports_done"] == ["114", "115"]


def test_refresh_route(client: Any, users: Any, engine: Any, monkeypatch: Any) -> None:
    with engine.begin() as conn:
        ingest.seed_sources(conn)
    users.login(client, ["analyst"])
    assert client.post("/api/v1/sources/cbu_rates/refresh").status_code == 403
    users.login(client, ["data_operator"])
    r = client.post("/api/v1/sources/cbu_rates/refresh")
    assert r.status_code == 409 and r.json()["code"] == "network_disabled"
    r = client.post("/api/v1/sources/narxtahlil_districts/refresh")
    assert r.status_code == 422 and r.json()["code"] == "not_refreshable"
    on = get_settings().model_copy(update={"allow_network_sources": True})
    monkeypatch.setattr(fetch, "get_settings", lambda: on)
    first = client.post("/api/v1/sources/siat_3780/refresh")
    assert first.status_code == 202 and first.json()["kind"] == "source.refresh"
    assert client.post("/api/v1/sources/siat_3780/refresh").json()["job_id"] == first.json()["job_id"]


# ------------------------------------------------------------------------------ deal register and the daily collector
@pytest.fixture
def registries(engine: Any) -> None:
    """Registry A and B from the stored lex.uz reference pages (no network), with the curated product mappings."""
    pages, rates = regulatory.pages_from_reference(read_reference(reference_dir()))
    with engine.begin() as conn:
        regulatory.load(conn, LocalObjectStore(get_settings().objects_dir), pages, rates)


REGISTER = [
    ("28/11/2026", "60732", "Пшеница 3 класс", "килограмм"),
    ("27/11/2026", "60732", "Пшеница 3 класс", "килограмм"),
    ("27/11/2026", "90764", "Портландцемент ПЦ II/А-П 42,5 Н (в мешках)", "тонна"),
    ("27/11/2026", "401734", "Аммиачная селитра «Б» (в мешках)", "килограмм"),
    ("26/11/2026", "55001", "Арматура А500С 12 мм", "тонна"),  # Registry A position 13 expired on 01.01.2025
    ("26/11/2026", "341", "Аргон газообразный в баллонах (штука)", "штука"),  # no catalogue product
]


def test_register_rows_carry_the_contracts_newest_deal() -> None:
    from xray.modules.sources.adapters.uzex import parse_deals_html

    parsed = parse_deals_html(_register(REGISTER))
    wheat = next(c for c in parsed.contracts if c.contract_id == "60732")
    assert (wheat.last_deal, wheat.product_id, wheat.unit_raw) == (date(2026, 11, 28), "wheat", "килограмм")
    assert parsed.meta == {"first_deal": "2026-11-26", "last_deal": "2026-11-28", "deals": "6"}


def test_registry_products_are_the_in_force_mappings(live: Any, registries: None) -> None:
    products = fetch.registry_products(live, "exchange_listed", TODAY)
    assert {"wheat", "cement", "sugar", "ammonium_nitrate", "urea"} <= products  # confirmed and needs_review
    assert not {"rebar", "steel_sheet"} & products  # position 13 is expired
    assert "beef" not in products  # Registry B only


def test_discovery_and_rotation_of_monitored_contracts() -> None:
    register = {
        "60732": {"name": "Пшеница 3 класс", "unit": "килограмм", "last_deal": "2026-11-28"},
        "90764": {"name": "Портландцемент ПЦ 400", "unit": "тонна", "last_deal": "2026-11-27"},
        "77001": {
            "name": "Пшеница 4 класс",
            "unit": "килограмм",
            "last_deal": "2026-10-20",
        },  # traded 40 days ago
        "55001": {"name": "Арматура А500С", "unit": "тонна", "last_deal": "2026-11-27"},
        "../1": {"name": "Пшеница", "unit": "тонна", "last_deal": "2026-11-28"},
    }
    found = fetch.discover(register, {"wheat", "cement"}, TODAY, 28)
    assert found == ["60732", "90764"]  # in the window, mapped to the registry, numeric
    config = {"contract_ids": ["17065", "90764"], "refetch_days": 7, "max_discovered_per_run": 1}
    cursor: dict[str, Any] = {"fetched": {"60732": "2026-11-25"}}
    assert fetch.monitoring_ids(cursor, config, TODAY, found) == (
        ["17065", "90764"],
        [],
    )  # 60732 fetched 4 days ago
    cursor = {"fetched": {"60732": "2026-11-20", "90764": "2026-11-28"}}
    assert fetch.monitoring_ids(cursor, config, TODAY, [*found, "60999"]) == (["17065", "90764"], ["60999"])
    # never fetched first, then the oldest fetch; the cap holds
    config["max_discovered_per_run"] = 5
    assert fetch.monitoring_ids(cursor, config, TODAY, [*found, "60999"])[1] == ["60999", "60732"]
    # a failed request counts as an attempt: an id without a page waits refetch_days instead of taking the cap daily
    cursor["attempted"] = {"60999": "2026-11-28", "60732": "2026-11-20"}
    assert fetch.monitoring_ids(cursor, config, TODAY, [*found, "60999"])[1] == ["60732"]


def test_register_then_discovered_monitoring(live: Any, registries: None) -> None:
    """uzex_contracts fetches the register into its checkpoint; uzex_monitoring then requests the configured ids and the
    register's contracts of in-force Registry A goods, and remembers when each was requested and fetched."""
    _configure(live, "uzex_contracts", page_length=4, max_register_pages=5)
    pages = {
        fetch.UZEX_DEALS.format(page=1, length=4): _register(REGISTER[:4]),
        fetch.UZEX_DEALS.format(page=2, length=4): _register(REGISTER[4:]),  # short page: the last
    }
    client = FakeClient(pages)
    run = fetch.refresh(live, "uzex_contracts", client=client, today=TODAY, overrides={"listing": False})
    assert client.requested == list(pages) and run["status"] == "succeeded"
    assert run["stats"]["overrides"] == {"listing": False}
    cursor = _checkpoint(live, "uzex_contracts")
    assert (cursor["last_register"], cursor["register_pages"], cursor["register_complete"]) == (
        "2026-11-29",
        2,
        "2026-11-29",
    ) and "last_listing" not in cursor
    assert cursor["register"]["60732"] == {
        "name": "Пшеница 3 класс",
        "unit": "килограмм",
        "last_deal": "2026-11-28",
    }
    assert set(cursor["register"]) == {"60732", "90764", "401734", "55001", "341"}

    _configure(live, "uzex_monitoring", contract_ids=["17065"], refetch_days=7, max_discovered_per_run=150)
    url = {cid: fetch.UZEX_MONITORING.format(cid=cid, start="2026-11-01", end="2026-11-30")
           for cid in ("17065", "60732", "90764", "401734")}  # fmt: skip
    page = _monitoring([("2026.11.27", "3 000", "3 100")])
    client = FakeClient({url["17065"]: page, url["60732"]: page, url["401734"]: page})  # 90764 fails
    run = fetch.refresh(live, "uzex_monitoring", client=client, today=TODAY)
    assert client.requested == [url["17065"], url["60732"], url["90764"], url["401734"]]  # no rebar, no argon
    discovery = run["stats"]["discovery"]
    assert (discovery["registry"], discovery["traded"], discovery["requested"]) == ("exchange_listed", 3, 3)
    assert run["status"] == "partially_succeeded" and run["stats"]["availability"]["failed"] == 1
    cursor = _checkpoint(live, "uzex_monitoring")
    assert cursor["fetched"] == {"17065": "2026-11-29", "60732": "2026-11-29", "401734": "2026-11-29"}
    assert cursor["attempted"] == {**cursor["fetched"], "90764": "2026-11-29"}  # the failed request too

    def requested(client: FakeClient) -> list[str]:
        return [u.split("contractid=")[1].split("&")[0] for u in client.requested]

    # the next day: only the configured id; every discovered one waits refetch_days, the failed one included
    client = FakeClient({})
    fetch.refresh(live, "uzex_monitoring", client=client, today=TODAY + timedelta(days=1))
    assert requested(client) == ["17065"]
    # a week on, all three are due again, oldest attempt first, then by id
    client = FakeClient({})
    fetch.refresh(live, "uzex_monitoring", client=client, today=TODAY + timedelta(days=7))
    assert requested(client) == ["17065", "60732", "90764", "401734"]
    # failures after the last stored page are still remembered (the checkpoint is saved at the end of the run)
    assert _checkpoint(live, "uzex_monitoring")["attempted"]["401734"] == "2026-12-06"


def test_an_incomplete_register_pass_is_not_complete(live: Any) -> None:
    _configure(live, "uzex_contracts", page_length=4, max_register_pages=5)
    pages: dict[str, bytes | Exception] = {
        fetch.UZEX_DEALS.format(page=1, length=4): _register(REGISTER[:4]),
        fetch.UZEX_DEALS.format(page=2, length=4): FetchFailed("p2", "HTTP 503", 503),
        fetch.UZEX_DEALS.format(page=3, length=4): _register(REGISTER[4:]),  # short
    }
    run = fetch.refresh(
        live, "uzex_contracts", client=FakeClient(pages), today=TODAY, overrides={"listing": False}
    )
    cursor = _checkpoint(live, "uzex_contracts")
    assert run["status"] == "partially_succeeded" and cursor["last_register"] == "2026-11-29"
    assert (
        "register_complete" not in cursor
    )  # page 2 is missing: the daily collector repeats the pass tomorrow
    assert fetch.daily_plan(live, TODAY + timedelta(days=1))["uzex_contracts"] == {
        "listing": True,
        "register": True,
    }


def test_a_discovery_failure_fails_the_run(live: Any, monkeypatch: Any) -> None:
    def broken(*_: Any) -> set[str]:
        raise RuntimeError("reg.entries unavailable")

    monkeypatch.setattr(fetch, "registry_products", broken)
    with pytest.raises(RuntimeError):
        fetch.refresh(live, "uzex_monitoring", client=FakeClient({}), today=TODAY)
    with live.connect() as conn:
        status = conn.execute(
            select(src.ingestion_runs.c.status)
            .where(src.ingestion_runs.c.source_id == "uzex_monitoring")
            .order_by(src.ingestion_runs.c.started_at.desc())
            .limit(1)
        ).scalar_one()
    assert status == "failed"  # never left running


def test_one_refresh_per_source_at_a_time(live: Any) -> None:
    from sqlalchemy import text

    with live.connect() as other:
        other.execute(text("SELECT pg_advisory_lock(hashtext('xray.source.fetch:cbu_rates'))"))
        try:
            with pytest.raises(Conflict) as refused:
                fetch.refresh(live, "cbu_rates", client=FakeClient({}), today=TODAY)
            assert refused.value.code == "refresh_running"
            # the daily collector says the source did not run, and goes on with the others
            out = fetch.daily(live, client=FakeClient({}), today=TODAY)
            assert out["sources"]["cbu_rates"]["status"] == "not_run"
            assert out["sources"]["cbu_rates"]["code"] == "refresh_running"
            assert out["sources"]["uzex_weekly_quotes"]["status"] == "failed"
        finally:
            other.execute(text("SELECT pg_advisory_unlock(hashtext('xray.source.fetch:cbu_rates'))"))
            other.commit()
    _configure(live, "cbu_rates", backfill_from=TODAY.isoformat())
    run = fetch.refresh(live, "cbu_rates", client=FakeClient({fetch.CBU_JSON.format(day="2026-11-29"): _cbu(TODAY)}),
                        today=TODAY)  # fmt: skip
    assert run["status"] == "succeeded"  # the lock was released


def test_daily_collector_cadence_and_failure_isolation(live: Any, registries: None) -> None:
    with live.begin() as conn:
        ingest.set_checkpoint(
            conn,
            "uzex_contracts",
            {"listing_complete": "2026-11-25", "register_complete": "2026-11-27", "register": {}},
            None,
        )
    _configure(live, "cbu_rates", backfill_from=TODAY.isoformat())
    _configure(live, "uzex_monitoring", contract_ids=["17065"])
    # listing 4 days old (due every 7), register 2 days old (due every 3): uzex_contracts is not due today
    plan = fetch.daily_plan(live, TODAY)
    assert plan == {"cbu_rates": {}, "uzex_contracts": None, "uzex_monitoring": {}, "uzex_weekly_quotes": {}}
    assert fetch.daily_plan(live, TODAY + timedelta(days=1))["uzex_contracts"] == {
        "listing": False,
        "register": True,
    }
    assert fetch.daily_plan(live, TODAY + timedelta(days=3))["uzex_contracts"] == {
        "listing": True,
        "register": True,
    }

    monitoring = fetch.UZEX_MONITORING.format(cid="17065", start="2026-11-01", end="2026-11-30")
    client = FakeClient(
        {
            fetch.CBU_JSON.format(day="2026-11-29"): FetchFailed("cbu", "HTTP 503", 503),
            monitoring: _monitoring([("2026.11.27", "12 900 000", "13 050 000")]),
        }
    )
    out = fetch.daily(live, client=client, today=TODAY)
    status = {k: v["status"] for k, v in out["sources"].items()}
    # CBU failed, the others still ran; uzex_contracts was not due; WeeklyQuotes index 404: failed run
    assert status == {"cbu_rates": "failed", "uzex_contracts": "not_due", "uzex_monitoring": "succeeded",
                      "uzex_weekly_quotes": "failed"}  # fmt: skip
    assert client.requested[0] == fetch.CBU_JSON.format(day="2026-11-29") and monitoring in client.requested
    with live.connect() as conn:
        runs = conn.execute(
            select(src.ingestion_runs.c.source_id, src.ingestion_runs.c.status)
            .where(src.ingestion_runs.c.id.in_([v["run_id"] for v in out["sources"].values() if "run_id" in v]))
        ).all()  # fmt: skip
    assert dict(runs) == {
        "cbu_rates": "failed",
        "uzex_monitoring": "succeeded",
        "uzex_weekly_quotes": "failed",
    }


def test_daily_collector_needs_the_network_switch(engine: Any) -> None:
    with pytest.raises(Conflict) as refused:
        fetch.daily(engine, client=FakeClient({}), today=TODAY)
    assert refused.value.code == "network_disabled"


def test_daily_cli_queues_one_collector_per_tashkent_day(engine: Any, monkeypatch: Any, capsys: Any) -> None:
    import argparse

    import xray.modules.sources.jobs  # noqa: F401  (registers the handlers)
    import xray.settings
    from xray.db.schema import ops
    from xray.modules.ops.jobs import registered_kinds
    from xray.modules.sources import cli

    assert "source.daily" in registered_kinds()
    args = argparse.Namespace(wait=False)
    assert cli._daily(args) == 2 and "network_disabled" in capsys.readouterr().out
    on = get_settings().model_copy(update={"allow_network_sources": True})
    monkeypatch.setattr(xray.settings, "get_settings", lambda: on)
    try:
        assert cli._daily(args) == 0 and cli._daily(args) == 0
        first, second = capsys.readouterr().out.splitlines()
        job_id = first.split()[2]
        assert (
            first.startswith("queued source.daily") and second == f"source.daily {job_id} is already queued"
        )
        with engine.begin() as conn:  # a failed (or cancelled) collector can be queued again the same day
            conn.execute(update(ops.jobs).where(ops.jobs.c.kind == "source.daily").values(status="failed"))
        assert cli._daily(args) == 0
        third = capsys.readouterr().out
        assert third.startswith("queued source.daily") and job_id not in third
    finally:
        with engine.begin() as conn:  # no worker in another test may pick it up
            conn.execute(delete(ops.jobs).where(ops.jobs.c.kind == "source.daily"))
