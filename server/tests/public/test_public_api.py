"""Public landing API (contract: xray/contracts/public.py): anonymous access, observed classes only, no seller names
or codes, attribution, empty snapshots, the per-IP rate limit and the per-snapshot cache.

The fixture snapshot holds every data class: the shared synthetic fixture (synthetic_evaluation sugar ranges and a
synthetic USD/UZS series) plus, added here, an observed_public sugar min/max series with named sellers, an observed
CBU USD/UZS series and a simulation_output sugar series with values no observed row has."""

from __future__ import annotations

import csv
import io
import json
import secrets
import sys
import zipfile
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
from xray.modules.public import numbers, service
from xray.modules.public import router as public_router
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
WEEKLY_DATASET = "uzex_weekly_quotes"  # the dataset id numbers.py reads
BUILT_AT = datetime(
    2026, 12, 2, 10, 0, tzinfo=UTC
)  # the fixture's build date: freshness is judged at 2026-12-02
LATEST_WEEK = date(2026, 11, 16)
SUGAR_ID = numbers.weekly_id(
    "Shakar (TS-2 toifali)"
)  # the headline's number: from the spec text, not the key
# (product_key, product_id, spec, segment, [(week Monday, quote)])
WEEKLY = [
    ("sugar~pubwq001", "sugar", "Shakar (TS-2 toifali)", "domestic",
     [(date(2026, 10, 12), "11800000"), (date(2026, 10, 19), "11895000"), (date(2026, 11, 2), "11920000"),
      (date(2026, 11, 9), "11920000"), (LATEST_WEEK, "11920000")]),
    ("sugar~pubwq002", "sugar", "Shakar (TS-1 toifali)", "domestic", [(date(2026, 10, 19), "10250000")]),
    ("flour~pubwq003", "flour", "Un (1-nav)", "domestic", [(date(2026, 10, 5), "4100000"), (LATEST_WEEK, "4059000")]),
    ("flour~pubwq000", "flour", "Un (oliy nav)", "domestic", [(date(2026, 10, 26), "5000000"), (LATEST_WEEK, "5100000")]),
    ("sugar~pubwq004", "sugar", "Shakar (eksport)", "export",
     [(date(2026, 10, 19), "9000000"), (LATEST_WEEK, "18000000")]),
]  # fmt: skip
BASE_RATE_FILE_ID = "reg-0000000000000000"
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
        _add_current(con)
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


def _add_current(con: duckdb.DuckDBPyConnection) -> None:
    """Current data: uzex.uz weekly quotes (product level) and the CBU base rate, at a pinned build date."""
    con.execute("UPDATE meta.snapshot SET built_at = ?", [BUILT_AT])
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, 'uzex_weekly_quotes', 'Sinov: uzex.uz haftalik kotirovkalari', "
        "'observed_public', 'posted_offer_prices', ?, ?, 0, '[]', NULL)",
        [WEEKLY_DATASET, date(2026, 10, 5), LATEST_WEEK],
    )
    con.execute(
        "INSERT INTO meta.datasets VALUES ('cbu_base_rate', 'cbu_base_rate', 'Sinov: MB asosiy stavkasi', "
        "'observed_public', 'interest_rates', ?, ?, 0, '[]', NULL)",
        [date(2025, 3, 20), date(2026, 11, 23)],
    )
    line = 0
    for key, product, spec, segment, quotes in WEEKLY:
        con.execute(
            "INSERT INTO norm.product_keys VALUES (?, ?, ?, ?, ?, '{}', 'unknown', 'so‘m', ?, '', '[]', 0, 1, "
            "NULL, NULL, '[]')",
            [key, WEEKLY_DATASET, product, spec, spec, segment],
        )
        for week, quote in quotes:
            line += 1
            entity = f"UZEX-{segment.upper()}"
            con.execute(
                "INSERT INTO obs.price_observations VALUES (" + ", ".join("?" * 32) + ")",
                [WEEKLY_DATASET, "observed_public", "uzex_weekly_quotes", f"{segment}:{spec}:{week}:exchange_quote",
                 week, None, "week", entity, entity, None, product, key, spec, "exchange", None, None, segment, None,
                 None, "exchange_quote", Decimal(quote), float(quote), "UZS", "unknown", "so‘m", None, None, None,
                 "accepted", True, "wq_file", line],
            )  # fmt: skip
    day, rows = date(2025, 3, 20), []
    while day <= date(2026, 11, 23):
        value, index = (13.5, 1) if day < date(2025, 3, 24) else (14.0, 2)
        rows.append(["cbu_base_rate", day, value, index])
        day += timedelta(days=1)
    con.executemany(
        "INSERT INTO obs.factor_observations VALUES (?, 'observed_public', 'cbu_base_rate', ?, 'day', ?, '% yillik', "
        f"'https://cbu.uz/', '{BASE_RATE_FILE_ID}', ?)",
        rows,
    )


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
    assert body["freshness_date"] == "2026-12-02"
    kinds = [i["kind"] for i in body["items"]]
    # uzex.uz monitoring of 2024 lies outside the source's open 4-week window: held back, on no public item.
    # The fixture's USD/UZS rate (July 2024) is stale: an old official rate is not served at all.
    assert kinds == ["headline", "exchange_quote", "cbu_base_rate"]
    items = {i["kind"]: i for i in body["items"]}
    for item in body["items"]:
        assert item["data_class"] == "observed_public" == item["result"]["context"]["provenance"]
        assert item["data_class_label"] == "Kuzatilgan · ochiq manba"
        assert item["result"]["context"]["dataset_id"] in {
            OBSERVED_DATASET,
            FX_DATASET,
            WEEKLY_DATASET,
            "cbu_base_rate",
        }
        assert item["as_of"] == item["period_end"]
        for ref in item["result"]["source_refs"]:
            assert ref["provenance"] == "observed_public" and ref["observation_ids"] == []
    text = json.dumps(body, ensure_ascii=False)
    # Synthetic and simulated rows never reach a highlight, and neither do seller names, codes or observation ids.
    assert "synthetic_evaluation" not in text and "simulation_output" not in text
    assert "fixture_uzex_daily" not in text and SIM_DATASET not in text and "99000000" not in text
    for seller, name in SELLERS.items():
        assert name not in text and f"{seller}:2024" not in text

    # The headline: sugar's weekly quote (the rule picks sugar; TS-1 has no quote in the latest week, the export
    # segment is another market), 4 weeks back from the latest week, the start quote being the one in force then.
    head = items["headline"]
    assert head["number_id"] == SUGAR_ID and head["stale"] is False
    assert head["shown"] == "+0,21%" and head["expected_cadence"] == "P7D"
    assert (head["period_start"], head["as_of"]) == ("2026-10-26", LATEST_WEEK.isoformat())
    assert (head["source_label"], head["source_url"]) == ("uzex.uz", "https://www.uzex.uz")
    facts = {f["name"]: f["value"] for f in head["result"]["facts"]}
    assert facts["number"] == pytest.approx(100 * (11_920_000 / 11_895_000 - 1))
    assert (Decimal(facts["start_value"]), facts["start_date"]) == (Decimal(11_895_000), "2026-10-19")
    assert (Decimal(facts["end_value"]), facts["end_date"]) == (Decimal(11_920_000), LATEST_WEEK.isoformat())
    assert any("Chakana narx emas" in x for x in head["result"]["quality"]["limitations"])

    # Flour has two specs with equal quotes in the window and in history: the rule takes the first spec text in
    # code-point order ("Un(1-nav)" < "Un(oliynav)"), not the bigger move or the key ("~pubwq000" sorts first), and the
    # item says it is 1 of 2 with the range and median of both.
    flour = items["exchange_quote"]
    assert (flour["number_id"], flour["shown"], flour["title_uz"]) == (
        numbers.weekly_id("Un (1-nav)"),
        "−1,00%",
        "Un (1-nav)",
    )
    spread = {f["name"]: f["value"] for f in flour["result"]["facts"]}
    assert spread["spec_count"] == 2
    assert (spread["spec_change_min_shown"], spread["spec_change_median_shown"], spread["spec_change_max_shown"]) == (
        "−1,00%", "+0,50%", "+2,00%",
    )  # fmt: skip
    assert "spec_count" not in {
        f["name"] for f in head["result"]["facts"]
    }  # sugar TS-2 is the only current spec
    assert any(
        "05.10.2026 da e’lon qilingan va 26.10.2026 haftasida" in x
        for x in flour["result"]["quality"]["limitations"]
    )

    rate = items["cbu_base_rate"]
    rate_facts = {f["name"]: f["value"] for f in rate["result"]["facts"]}
    assert (rate["number_id"], rate["shown"], rate["stale"]) == ("cbu.base_rate", "14%", False)
    assert (rate_facts["value_date"], rate_facts["window_start"]) == ("2025-03-24", "2025-03-24")
    assert rate_facts["swing_window_days"] == 30 and rate_facts["swing_comparison"] == ">="
    assert "asosiy stavkasiga teng yoki undan yuqori" in rate_facts["swing_definition"]
    assert rate["source_url"].startswith("https://cbu.uz/")

    assert OBSERVED_DATASET not in text and "shakar min/maks" not in text


def test_history_shows_only_inside_the_open_window(anonymous, engine, snapshots, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Lifting the hold (no open-window sources) is the only thing that brings the 2024 series back: then it is
    history (stale, no number id), with its same-seller-set comparison as facts."""
    _current(engine, snapshots, "full")
    monkeypatch.setattr(numbers, "OPEN_WINDOW_DAYS", {})
    public_router.cache.clear()
    try:
        items = {i["kind"]: i for i in anonymous.get(f"{API}/highlights").json()["items"]}
    finally:
        public_router.cache.clear()
    sugar = items["sugar_daily_range"]
    assert sugar["stale"] is True and sugar["number_id"] is None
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
    # The same-seller-set comparison travels with the history series as facts.
    compare = {f["name"]: f["value"] for f in sugar["result"]["facts"]}
    i_end = len(DAYS) - 2  # the last day with both sellers
    start, end = (
        (_min_price("A", 0) + _min_price("B", 0)) / 2,
        (_min_price("A", i_end) + _min_price("B", i_end)) / 2,
    )
    assert compare["change_pct"] == pytest.approx(float(round((end / start - 1) * 100, 2)))
    assert (compare["start_date"], compare["end_date"]) == (DAYS[0].isoformat(), DAYS[i_end].isoformat())
    assert compare["sellers"] == 2


def test_evidence_lists_the_rows_the_formula_and_a_pack(anonymous, engine, snapshots) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = _current(engine, snapshots, "full")
    number_id = SUGAR_ID
    resp = anonymous.get(f"{API}/evidence/{number_id}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["number_id"], body["snapshot_id"], body["shown"], body["precision"]) == (
        number_id, snapshot_id, "+0,21%", 2,
    )  # fmt: skip
    assert body["verify_command"] == f"xray verify {number_id}" and body["stale"] is False
    assert (body["window_start"], body["window_end"], body["as_of"]) == (
        "2026-10-26",
        "2026-11-16",
        "2026-11-16",
    )
    assert "100 × (P_oxirgi / P_boshlang‘ich − 1)" in body["formula"]
    assert body["method_id"] == "public.weekly_quote_change" and body["data_class"] == "observed_public"
    # Exactly the quotes used, in order, with their lineage (the 12.10 quote is not in force at the window start).
    assert [(r["role"], r["obs_date"], r["line"]) for r in body["rows"]] == [
        ("start", "2026-10-19", 2), ("context", "2026-11-02", 3), ("context", "2026-11-09", 4),
        ("end", "2026-11-16", 5),
    ]  # fmt: skip
    assert Decimal(body["value"]) == 100 * (Decimal(11_920_000) / Decimal(11_895_000) - 1)

    pack = anonymous.get(f"{API}/evidence/{number_id}/pack")
    assert pack.status_code == 200 and pack.headers["content-type"] == "application/zip"
    assert "attachment" in pack.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(pack.content))
    assert sorted(z.namelist()) == [
        f"{number_id}/{n}" for n in ("README.txt", "method.json", "rows.csv", "sources.csv")
    ]
    rows = list(csv.DictReader(io.StringIO(z.read(f"{number_id}/rows.csv").decode())))
    assert [(r["role"], r["obs_date"], r["value"], r["line"]) for r in rows][0] == (
        "start", "2026-10-19", "11895000.0000", "2",
    )  # fmt: skip
    method = json.loads(z.read(f"{number_id}/method.json"))
    assert method["shown"] == "+0,21%" and "rows" not in method
    assert (
        anonymous.get(f"{API}/evidence/{number_id}/pack").content == pack.content
    )  # same evidence, same bytes

    # The id this number was published under before ids stopped embedding the product key still resolves to it.
    legacy = anonymous.get(f"{API}/evidence/uzex.wq4w.sugar~3d8a3875")
    assert legacy.status_code == 200 and legacy.json()["number_id"] == number_id
    assert legacy.json()["shown"] == "+0,21%"
    assert anonymous.get(f"{API}/evidence/uzex.wq4w.sugar~absent").json()["code"] == "unknown_number"
    assert anonymous.get(f"{API}/evidence/other.number").status_code == 404
    assert anonymous.get(f"{API}/evidence/BAD%20ID").status_code == 422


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
    # Only observed datasets cover sugar (daily ranges and weekly quotes); the synthetic fixture and the simulated
    # series do not count.
    assert sugar["coverage"] == "observed"
    assert sugar["datasets"] == [
        "Sinov: uzex.uz haftalik kotirovkalari"
    ]  # 2024 monitoring: outside the window
    assert sugar["latest_observation"] == LATEST_WEEK.isoformat()
    flour = by_name["Bugʻdoy va un"]
    assert flour["coverage"] == "observed" and flour["datasets"] == ["Sinov: uzex.uz haftalik kotirovkalari"]
    others = [i for i in body["items"] if i["name_uz"] not in ("Shakar", "Bugʻdoy va un")]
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

    def counting(conn, con, snapshot_id):  # type: ignore[no-untyped-def]
        calls.append(snapshot_id)
        return real(conn, con, snapshot_id)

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


def test_teaser_is_204_when_a_cited_source_has_no_rows_in_the_snapshot(
    anonymous, engine, snapshots, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    """A run calibrated on rows the current snapshot no longer holds (removed or quarantined) is never shown."""
    _current(engine, snapshots, "full")
    targets = {
        "calibration": [
            {"name": "monthly_price_growth", "status": "ok", "dataset_ids": ["uzex_monitoring"],
             "window": {"start": "2024-03-18", "end": "2024-09-03"}},
        ]
    }  # fmt: skip
    monkeypatch.setattr(
        service,
        "latest_calibrated_run",
        lambda _conn: {"id": "run-removed-rows", "calibration_targets": targets},
    )
    built: list[str] = []
    monkeypatch.setattr(service, "_teaser", lambda _conn, run: built.append(run["id"]))
    response = anonymous.get(f"{API}/simulation-teaser")
    assert response.status_code == 204 and response.content == b""
    assert built == []  # rejected before any result is read


def test_sources_admissible_needs_rows_of_every_cited_dataset_inside_its_window() -> None:
    import duckdb

    con = duckdb.connect()
    con.execute("CREATE SCHEMA obs")
    for table in ("price_observations", "supply_observations", "factor_observations"):
        con.execute(f"CREATE TABLE obs.{table} (dataset_id VARCHAR, obs_date DATE)")
    con.execute("INSERT INTO obs.price_observations VALUES ('weekly', DATE '2026-11-02')")
    con.execute("INSERT INTO obs.factor_observations VALUES ('cbu', DATE '2026-11-10')")

    def target(
        datasets: list[str], start: str = "2026-11-01", end: str = "2026-11-30", status: str = "ok"
    ) -> dict:  # type: ignore[type-arg]
        return {"status": status, "dataset_ids": datasets, "window": {"start": start, "end": end}}

    def ok(*targets: dict) -> bool:  # type: ignore[type-arg]
        return service.sources_admissible(con, {"calibration": list(targets)})

    assert ok(target(["weekly", "cbu"]))
    assert not ok(target(["weekly", "removed"]))  # a cited dataset with no rows at all
    assert not ok(target(["weekly"], "2024-03-18", "2024-09-03"))  # rows exist, but not inside the window
    assert ok(target(["weekly"]), target(["gone"], status="insufficient"))  # unused targets are not inputs
    assert not ok(target([]))  # nothing to check
    assert not ok()  # no target the run was calibrated on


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

    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    # On a snapshot without the rows the calibration cited, the run is not admissible and the section stays hidden;
    # on the snapshot that holds them (the reference series it was calibrated on), it is shown.
    _current(engine, snapshots, "full")
    assert client.get(f"{API}/simulation-teaser").status_code == 204
    _make_current(engine, reference, tmp_path / "reference.duckdb")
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
