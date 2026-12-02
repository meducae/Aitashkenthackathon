"""Live refresh (source.refresh) with a fake HTTP client: the network gate, CBU backfill with checkpoints and contiguous
days, monitoring windows from checkpoints with an exclusive end, configured contract ids only, robots refusals counted,
duplicates as no-ops, and the refresh route."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from sqlalchemy import delete, select, update

from xray.core.timeutil import tashkent_today, utcnow
from xray.db.schema import src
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
    touched = ("cbu_rates", "uzex_monitoring")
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
