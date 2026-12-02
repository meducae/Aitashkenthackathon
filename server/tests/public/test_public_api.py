"""Public landing API (contract: xray/contracts/public.py): anonymous access, observed classes only, no seller names
or codes, attribution, empty snapshots, the per-IP rate limit and the per-snapshot cache.

The fixture snapshot holds every data class: the shared synthetic fixture (synthetic_evaluation sugar ranges and a
synthetic USD/UZS series) plus, added here, an observed_public sugar min/max series with named sellers, an observed
CBU USD/UZS series and a simulation_output sugar series with values no observed row has."""

from __future__ import annotations

import json
import secrets
import sys
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from xray.core.objectstore import LocalObjectStore
from xray.db.schema import ana
from xray.modules.public import router as public_router
from xray.modules.public import service
from xray.modules.regulatory import service as regulatory
from xray.modules.regulatory.reference import read_reference
from xray.settings import get_settings
from xray.warehouse.access import invalidate_cache
from xray.warehouse.contract import CONTRACT_VERSION, create_contract_tables
from xray.warehouse.testing import build_fixture_snapshot

API = "/api/v1/public"
OBSERVED_DATASET = "pub_uzex_sugar"
FX_DATASET = "pub_cbu_rates"
SIM_DATASET = "pub_sim_sugar"
SUGAR_KEY = "sugar~pub00001"
SELLERS = {"A": "Haqiqiy Shakar Zavodi", "B": "Boshqa Shakar Korxonasi"}  # named: must never reach the API
SIM_PRICE = Decimal("99000000")
DAYS = [
    date(2024, 3, 18) + timedelta(days=i)
    for i in range(14)
    if (date(2024, 3, 18) + timedelta(days=i)).weekday() < 5
]


def _min_price(seller: str, i: int) -> Decimal:
    return Decimal(10_000_000 + (200_000 if seller == "B" else 0) + 50_000 * i)


def _price_row(
    dataset: str, cls: str, source: str, seller: str, i: int, day: date, kind: str, price: Decimal
) -> list[Any]:
    return [
        dataset, cls, source, f"{seller}:{day.isoformat()}:{kind}", day, None, "day", seller, seller, None,
        "sugar", SUGAR_KEY, "Shakar (sinov)", "exchange", "spot", None, "domestic", None, None, kind, price,
        float(price), "UZS", "t", "so‘m/t", None, None, None, "accepted", True, f"{dataset}_file", i + 1,
    ]  # fmt: skip


def _add_every_class(path: Path) -> None:
    con = duckdb.connect(str(path))
    try:
        con.execute(
            "INSERT INTO norm.product_keys VALUES (?, ?, 'sugar', 'Shakar (sinov)', 'Сахар', '{}', 't', 'so‘m/t', "
            "'domestic', 'spot', '[]', 0, 2, NULL, NULL, '[]')",
            [SUGAR_KEY, OBSERVED_DATASET],
        )
        datasets = [
            (OBSERVED_DATASET, "uzex_monitoring", "Sinov: uzex.uz shakar min/maks", "observed_public", "exchange_price_range"),
            (FX_DATASET, "cbu_rates", "Sinov: MB rasmiy kursi", "observed_public", "exchange_rates"),
            (SIM_DATASET, "simulation", "Sinov: simulyatsiya", "simulation_output", "exchange_price_range"),
        ]  # fmt: skip
        for d in datasets:
            con.execute(
                "INSERT INTO meta.datasets VALUES (?, ?, ?, ?, ?, ?, ?, 0, '[]', NULL)",
                [*d, DAYS[0], DAYS[-1]],
            )
        for seller, name in SELLERS.items():
            con.execute(
                "INSERT INTO obs.entities VALUES (?, ?, 'enterprise', ?, ?, false, NULL, NULL, true)",
                [OBSERVED_DATASET, seller, name, seller],
            )
        for i, day in enumerate(DAYS):
            for seller in SELLERS:
                if seller == "B" and day == DAYS[-1]:
                    continue  # the last day has one seller only: the headline must not compare it
                low = _min_price(seller, i)
                for kind, price in (("range_min", low), ("range_max", low + 20_000)):
                    con.execute(
                        "INSERT INTO obs.price_observations VALUES (" + ", ".join("?" * 32) + ")",
                        _price_row(
                            OBSERVED_DATASET,
                            "observed_public",
                            "uzex_monitoring",
                            seller,
                            i,
                            day,
                            kind,
                            price,
                        ),
                    )
                    con.execute(
                        "INSERT INTO obs.price_observations VALUES (" + ", ".join("?" * 32) + ")",
                        _price_row(SIM_DATASET, "simulation_output", "simulation", f"V-{seller}", i, day, kind,
                                   SIM_PRICE),
                    )  # fmt: skip
            con.execute(
                "INSERT INTO obs.factor_observations VALUES (?, 'observed_public', 'usd_uzs', ?, 'day', ?, "
                "'UZS per USD', 'https://cbu.uz/', 'cbu_file', ?)",
                [FX_DATASET, day, 12_600.0 + i, i + 1],
            )
    finally:
        con.close()


def _empty_snapshot(path: Path) -> None:
    con = duckdb.connect(str(path))
    try:
        create_contract_tables(con)
        con.execute(
            "INSERT INTO meta.snapshot VALUES ('snp_empty', ?, 'test', ?, '{}', '{}')",
            [datetime(2026, 12, 2, tzinfo=UTC), CONTRACT_VERSION],
        )
    finally:
        con.close()


def _make_current(engine, snapshot_id: str, path: Path) -> None:  # type: ignore[no-untyped-def]
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(
            id=snapshot_id, status="ready", code_version="test", inputs={"fixture": True}, path=str(path),
            is_current=True,
        )  # fmt: skip
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[ana.snapshots.c.id],
                set_={"status": "ready", "path": str(path), "is_current": True},
            )
        )
    invalidate_cache()


@pytest.fixture(scope="module")
def snapshots(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, tuple[str, Path]]]:  # type: ignore[no-untyped-def]
    base = tmp_path_factory.mktemp("public")
    tag = secrets.token_hex(3)
    full, empty, synthetic_only = (
        base / "every_class.duckdb",
        base / "empty.duckdb",
        base / "synthetic.duckdb",
    )
    build_fixture_snapshot(full)
    _add_every_class(full)
    build_fixture_snapshot(synthetic_only)
    _empty_snapshot(empty)
    with engine.connect() as conn:
        previous = conn.execute(
            select(ana.snapshots.c.id, ana.snapshots.c.path).where(ana.snapshots.c.is_current)
        ).first()
    # Registry B from the committed lex.uz pages (no network, no reference rates: other modules own those).
    pages, _ = regulatory.pages_from_reference(read_reference(get_settings().reference_dir / "regulatory"))
    with engine.begin() as conn:
        regulatory.load(conn, LocalObjectStore(get_settings().objects_dir), pages, [])
    yield {
        "full": (f"snp_public_full_{tag}", full),
        "empty": (f"snp_public_empty_{tag}", empty),
        "synthetic": (f"snp_public_synthetic_{tag}", synthetic_only),
    }
    with engine.begin() as conn:
        conn.execute(
            update(ana.snapshots).where(ana.snapshots.c.id.like("snp_public_%")).values(is_current=False)
        )
        if previous is not None:
            conn.execute(
                update(ana.snapshots).where(ana.snapshots.c.id == previous.id).values(is_current=True)
            )
    invalidate_cache()


@pytest.fixture(autouse=True)
def _fresh_limits() -> Iterator[None]:
    public_router.limiter.reset()
    public_router.cache.clear()
    yield
    public_router.limiter.reset()
    public_router.cache.clear()


@pytest.fixture()
def anonymous(client):  # type: ignore[no-untyped-def]
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    return client


def _current(engine, snapshots, name: str) -> str:  # type: ignore[no-untyped-def]
    snapshot_id, path = snapshots[name]
    _make_current(engine, snapshot_id, path)
    return snapshot_id


def test_anonymous_access(anonymous, engine, snapshots) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = _current(engine, snapshots, "full")
    for route in ("highlights", "registry-coverage"):
        resp = anonymous.get(f"{API}/{route}")
        assert resp.status_code == 200, resp.text
        assert resp.json()["snapshot_id"] == snapshot_id
        assert resp.headers["cache-control"] == "public, max-age=60"
    assert anonymous.get(f"{API}/simulation-teaser").status_code in (200, 204)


def test_highlights_carry_observed_data_only(anonymous, engine, snapshots) -> None:  # type: ignore[no-untyped-def]
    _current(engine, snapshots, "full")
    resp = anonymous.get(f"{API}/highlights")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    items = {i["kind"]: i for i in body["items"]}
    assert list(items) == ["headline", "sugar_daily_range", "usd_uzs"]
    for item in body["items"]:
        assert item["data_class"] == "observed_public" == item["result"]["context"]["provenance"]
        assert item["data_class_label"] == "Kuzatilgan · ochiq manba"
        assert item["result"]["context"]["dataset_id"] in {OBSERVED_DATASET, FX_DATASET}
        for ref in item["result"]["source_refs"]:
            assert ref["provenance"] == "observed_public" and ref["observation_ids"] == []
    text = json.dumps(body, ensure_ascii=False)
    # Synthetic and simulated rows never reach a highlight, and neither do seller names, codes or observation ids.
    assert "synthetic_evaluation" not in text and "simulation_output" not in text
    assert "fixture_uzex_daily" not in text and SIM_DATASET not in text and "99000000" not in text
    for seller, name in SELLERS.items():
        assert name not in text and f"{seller}:2024" not in text

    sugar = items["sugar_daily_range"]
    assert (sugar["source_label"], sugar["source_url"]) == ("uzex.uz", "https://www.uzex.uz")
    assert (sugar["period_start"], sugar["period_end"]) == (DAYS[0].isoformat(), DAYS[-1].isoformat())
    table = sugar["result"]["tables"][0]
    names = [c["name"] for c in table["columns"]]
    assert names == ["period", "value_min", "value_max", "observations", "entities"]
    first = dict(zip(names, table["rows"][0], strict=True))
    assert (
        Decimal(first["value_min"]) == (_min_price("A", 0) + _min_price("B", 0)) / 2
    )  # median across sellers
    assert first["entities"] == 2
    last = dict(zip(names, table["rows"][-1], strict=True))
    assert last["entities"] == 1

    headline = items["headline"]
    facts = {f["name"]: f["value"] for f in headline["result"]["facts"]}
    assert headline["result"]["facts"][0]["name"] == "change_pct"
    i_end = len(DAYS) - 2  # the last day with both sellers
    start, end = (
        (_min_price("A", 0) + _min_price("B", 0)) / 2,
        (_min_price("A", i_end) + _min_price("B", i_end)) / 2,
    )
    assert facts["change_pct"] == pytest.approx(float(round((end / start - 1) * 100, 2)))
    assert (facts["start_date"], facts["end_date"]) == (DAYS[0].isoformat(), DAYS[i_end].isoformat())
    assert facts["sellers"] == 2
    assert (headline["period_start"], headline["period_end"]) == (
        DAYS[0].isoformat(),
        DAYS[i_end].isoformat(),
    )

    fx = items["usd_uzs"]
    assert fx["source_url"].startswith("https://cbu.uz/")
    assert [r[1] for r in fx["result"]["tables"][0]["rows"]] == [12_600.0 + i for i in range(len(DAYS))]


def test_synthetic_only_snapshot_has_no_highlights(anonymous, engine, snapshots) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = _current(engine, snapshots, "synthetic")
    body = anonymous.get(f"{API}/highlights").json()
    assert body == {**body, "snapshot_id": snapshot_id, "items": []}
    coverage = anonymous.get(f"{API}/registry-coverage").json()
    assert {i["coverage"] for i in coverage["items"]} == {"not_observed"}


def test_empty_snapshot_gives_empty_lists(anonymous, engine, snapshots) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = _current(engine, snapshots, "empty")
    resp = anonymous.get(f"{API}/highlights")
    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == [] and resp.json()["snapshot_id"] == snapshot_id
    coverage = anonymous.get(f"{API}/registry-coverage")
    assert coverage.status_code == 200, coverage.text
    assert all(i["coverage"] == "not_observed" and i["datasets"] == [] for i in coverage.json()["items"])


def test_registry_b_coverage(anonymous, engine, snapshots) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = _current(engine, snapshots, "full")
    body = anonymous.get(f"{API}/registry-coverage").json()
    assert body["registry_id"] == "essential_goods" and body["snapshot_id"] == snapshot_id
    assert body["source_url"].startswith("https://lex.uz/")
    assert "716-son qarori" in body["legal_basis"] and "1-ilova" in body["legal_basis"]
    assert [i["position"] for i in body["items"]] == list(
        range(1, 11)
    )  # ten goods, counted from the stored text
    by_name = {i["name_uz"]: i for i in body["items"]}
    sugar = by_name["Shakar"]
    # Only the observed dataset covers sugar; the synthetic fixture and the simulated series do not count.
    assert sugar["coverage"] == "observed" and sugar["datasets"] == ["Sinov: uzex.uz shakar min/maks"]
    assert sugar["latest_observation"] == DAYS[-1].isoformat()
    others = [i for i in body["items"] if i["name_uz"] != "Shakar"]
    assert all(i["coverage"] == "not_observed" and i["latest_observation"] is None for i in others)


def test_rate_limit_answers_429_problem(anonymous, engine, snapshots, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _current(engine, snapshots, "empty")
    monkeypatch.setattr(public_router.limiter, "limit", 3)
    statuses = [anonymous.get(f"{API}/highlights").status_code for _ in range(3)]
    assert statuses == [200, 200, 200]
    resp = anonymous.get(f"{API}/registry-coverage")  # the limit covers every public route together
    assert resp.status_code == 429
    assert resp.headers["content-type"].startswith("application/problem+json")
    problem = resp.json()
    assert problem["code"] == "rate_limited" and problem["status"] == 429 and problem["retry_after"] >= 1
    assert problem["request_id"]
    # Another client is not affected.
    assert public_router.limiter.hit("198.51.100.7") is None


def test_headline_compares_the_same_seller_set() -> None:
    """The headline's two ends are days of one seller set: the set seen on the most days, at least two sellers."""
    ab, abc, a = ("A", "B"), ("A", "B", "C"), ("A",)
    days = [("d1", 2), ("d2", 3), ("d3", 2), ("d4", 2), ("d5", 1)]
    sets = {"d1": ab, "d2": abc, "d3": ab, "d4": ab, "d5": a}
    # One day with an extra seller neither removes the headline nor becomes an end of it.
    assert service.comparison_days(days, sets) == ["d1", "d3", "d4"]
    # Same count, different sellers: not comparable.
    assert service.comparison_days([("d1", 2), ("d2", 2)], {"d1": ("A", "B"), "d2": ("A", "C")}) == []
    # A single seller is never a headline (a median over one seller is that seller's price).
    assert service.comparison_days([("d1", 1), ("d2", 1)], {"d1": a, "d2": a}) == []
    # Ties on days go to the larger set; a count that disagrees with the set is skipped.
    tie = [("d1", 2), ("d2", 3), ("d3", 2), ("d4", 3), ("d5", 2)]
    assert service.comparison_days(tie, {"d1": ab, "d2": abc, "d3": ab, "d4": abc, "d5": ("A",)}) == [
        "d2",
        "d4",
    ]


def test_series_too_long_for_one_table_stays_daily(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Past the inline row limit the highlight shows the most recent daily window, never a weekly series."""
    con = duckdb.connect()
    con.execute("CREATE SCHEMA obs")
    con.execute(
        "CREATE TABLE obs.price_observations (dataset_id VARCHAR, product_key VARCHAR, price_type VARCHAR, "
        "obs_date DATE, eligible BOOLEAN)"
    )
    con.execute("INSERT INTO obs.price_observations VALUES ('d', 'k', 'range_min', DATE '2026-11-30', true)")
    calls: list[Any] = []

    def fake_series(_con, _snapshot, req):  # type: ignore[no-untyped-def]
        calls.append(req)
        if req.date_from is None:
            raise service.UnprocessableData("too long", code="window_too_long")
        return "daily window"

    monkeypatch.setattr(service.observations, "series", fake_series)
    assert service._series(con, "snp", "d", "k") == "daily window"
    assert [c.freq for c in calls] == ["day", "day"]
    assert calls[1].date_to == date(2026, 11, 30)
    assert (calls[1].date_to - calls[1].date_from).days == service.MAX_INLINE_ROWS - 1


def test_rate_limiter_window_and_bounded_table() -> None:
    from xray.modules.public.limits import RateLimiter

    limiter = RateLimiter(2, 10.0, max_clients=3)
    assert [limiter.hit("a", now=0.0), limiter.hit("a", now=1.0)] == [None, None]
    assert limiter.hit("a", now=2.0) == 8
    assert limiter.hit("a", now=10.5) is None  # a new window
    for ip in ("b", "c", "d"):
        limiter.hit(ip, now=11.0)
    assert len(limiter._clients) == 3 and "a" not in limiter._clients  # least recently seen dropped


def test_cache_is_keyed_by_snapshot(anonymous, engine, snapshots, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls: list[str] = []
    real = service.highlights

    def counting(con, snapshot_id):  # type: ignore[no-untyped-def]
        calls.append(snapshot_id)
        return real(con, snapshot_id)

    monkeypatch.setattr(service, "highlights", counting)
    full = _current(engine, snapshots, "full")
    first = anonymous.get(f"{API}/highlights").json()
    again = anonymous.get(f"{API}/highlights").json()
    assert calls == [full] and again == first  # the second request is served from the cache

    empty = _current(engine, snapshots, "empty")
    other = anonymous.get(f"{API}/highlights").json()
    assert calls == [full, empty] and other["snapshot_id"] == empty and other["items"] == []

    _current(engine, snapshots, "full")
    assert anonymous.get(f"{API}/highlights").json() == first and calls == [full, empty]


def test_teaser_is_204_without_a_calibrated_run(anonymous, engine, snapshots) -> None:  # type: ignore[no-untyped-def]
    _current(engine, snapshots, "full")
    with engine.connect() as conn:
        latest = service.latest_calibrated_run(conn)
    resp = anonymous.get(f"{API}/simulation-teaser")
    if latest is None:
        assert resp.status_code == 204 and resp.content == b""
    else:  # another module of this test session already made one
        assert resp.status_code == 200 and resp.json()["run_id"] == str(latest["id"])


@pytest.mark.slow
def test_teaser_without_stored_results_is_204(anonymous, engine, snapshots, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """A calibrated run whose results are missing from the object store hides the section instead of a 500."""
    _current(engine, snapshots, "full")
    monkeypatch.setattr(
        service, "latest_calibrated_run", lambda _conn: {"id": "run-missing", "calibration_targets": {}}
    )

    def missing(_conn, _run):  # type: ignore[no-untyped-def]
        raise FileNotFoundError("5dd0e54b")

    monkeypatch.setattr(service, "_teaser", missing)
    response = anonymous.get(f"{API}/simulation-teaser")
    assert response.status_code == 204
    assert response.content == b""


def test_teaser_shows_a_calibrated_run_with_its_label(client, users, engine, snapshots, tmp_path) -> None:  # type: ignore[no-untyped-def]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "simulation"))
    try:
        from reference_snapshot import register  # the simulation tests' real reference series
        from test_calibration import WINDOWS
        from test_runs_api import drain
    finally:
        sys.path.pop(0)

    reference = register(engine, tmp_path)
    users.login(client, ["analyst"])
    ref = client.post(
        "/api/v1/calibration/runs", json={"snapshot_id": reference, "activate": False, **WINDOWS}
    )
    assert ref.status_code == 202, ref.text
    assert drain(engine, "simulation.calibration") == ["succeeded"]
    calibration = client.get(f"/api/v1/calibration/runs/{ref.json()['calibration_run_id']}").json()
    parameter_set = calibration["results"]["parameter_sets"][0]["parameter_set_id"]
    scenario = client.post(
        "/api/v1/simulation/scenarios",
        json={
            "name": "Ommaviy sahifa sinovi",
            "products": ["a"],
            "start_date": "2025-01-06",
            "horizon_days": 28,
            "parameter_set_id": parameter_set,
            "population": {"owners": 6},
            "shocks": [{"target": "wholesale_price", "unit": "percent_change", "value": 10, "start_day": 7}],
            "replicates": 2,
        },
    )
    assert scenario.status_code == 201, scenario.text
    job = client.post(
        "/api/v1/simulation/runs", json={"scenario_id": scenario.json()["id"], "run_detectors": False}
    )
    assert job.status_code == 202, job.text
    assert drain(engine, "simulation.run") == ["succeeded"]

    _current(engine, snapshots, "full")
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    resp = client.get(f"{API}/simulation-teaser")
    assert resp.status_code == 200, resp.text
    teaser = resp.json()
    assert teaser["data_class"] == "simulation_output" == teaser["result"]["context"]["provenance"]
    assert teaser["label_uz"] == "Simulyatsiya natijasi — kuzatuv emas"
    assert teaser["scenario_label"] == "Ommaviy sahifa sinovi"
    assert teaser["calibration_targets"] and all("—" in t for t in teaser["calibration_targets"])
    assert all(r["provenance"] == "simulation_output" for r in teaser["result"]["source_refs"])
    table = teaser["result"]["tables"][0]
    assert table["name"] == "series"
    assert [c["name"] for c in table["columns"]] == ["period", "value", "value_lo", "value_hi", "baseline"]
    assert table["rows"] and all(r[1] is not None and r[4] is not None for r in table["rows"])
    assert {f["name"] for f in teaser["result"]["facts"]} >= {"per_unit_diff", "exp_change"}
    # Simulated numbers never appear among the observed highlights.
    highlights = json.dumps(client.get(f"{API}/highlights").json())
    assert "simulation_output" not in highlights and teaser["run_id"] not in highlights
