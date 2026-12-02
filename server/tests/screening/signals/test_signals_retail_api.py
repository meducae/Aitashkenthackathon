"""retail_synchronization (AI-11) as a service and a route: daily retail_shelf observations of a snapshot dataset
through the retail detector into a queue whose card evidence recomputes, honest ineligibility, permissions."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from statistics import median

import duckdb
import pytest
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from test_signals_retail import MOVE_DAY, THREE_UP, market, rows

from xray.db.schema import ana
from xray.modules.screening.signals.retail_service import RetailSyncRequest, retail_synchronization
from xray.warehouse.access import fixture_context, invalidate_cache
from xray.warehouse.testing import DATASET, build_fixture_snapshot

RETAIL = "retail_shelf_test"
SNAPSHOT_ID = "snp_retail_fixture"
URL = "/api/v1/analysis/retail-synchronization"


def _with_retail(path: Path) -> Path:
    build_fixture_snapshot(path)
    frame = rows(market(THREE_UP))
    frame.loc[0, "owner_id"] = None  # one row of an unknown owner: evidence only
    con = duckdb.connect(str(path))
    con.execute(
        "INSERT INTO meta.datasets (dataset_id, source_id, label, provenance, observation_kind, rows, notes) "
        "VALUES (?, 'test', 'Javon narxlari (test)', 'synthetic_evaluation', 'retail_observations', ?, '{}')",
        [RETAIL, len(frame)],
    )
    # the same market as receipt lines too, in the same dataset: each run reads one price type only
    shelf_and_receipts = [
        (r, "retail_shelf", r.row_id, r.source_file_id) for r in frame.itertuples(index=False)
    ] + [(r, "receipt_line", f"{r.row_id}:rcpt", "receipts.csv") for r in frame.itertuples(index=False)]
    for r, price_type, row_id, file_id in shelf_and_receipts:
        con.execute(
            "INSERT INTO obs.price_observations (dataset_id, data_class, source_id, observation_id, obs_date, freq, "
            "entity_id, owner_id, product_id, product_key, spec_label, market_type, region_id, price_type, price, "
            "price_value, currency, unit, price_unit_label, promo, reliability_state, eligible, _file_id, _line) "
            "VALUES (?, 'synthetic_evaluation', 'test', ?, ?, 'day', ?, ?, ?, ?, 'oil 1 l', 'retail', ?, "
            "?, ?, ?, 'UZS', 'dona', 'so‘m/dona', ?, 'accepted', true, ?, ?)",
            [
                RETAIL,
                row_id,
                r.obs_date,
                r.entity_id,
                r.owner_id,
                r.sku,
                r.product_key,
                r.region_id,
                price_type,
                r.price,
                r.price,
                r.promo,
                file_id,
                r.source_line,
            ],
        )
    con.close()
    return path


@pytest.fixture(scope="module")
def retail_snapshot(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _with_retail(tmp_path_factory.mktemp("retail") / "fixture.duckdb")


def _table(result, name: str) -> list[dict]:  # type: ignore[no-untyped-def]
    t = next(t for t in result["tables"] if t["name"] == name)
    names = [c["name"] for c in t["columns"]]
    return [dict(zip(names, r, strict=True)) for r in t["rows"]]


def test_three_owners_up_against_a_flat_control_is_one_recomputable_card(retail_snapshot: Path) -> None:
    ctx = fixture_context(str(retail_snapshot))
    try:
        req = RetailSyncRequest(dataset_id=RETAIL, search_region=["s"], control_region=["c"])
        out = retail_synchronization(ctx, req).model_dump(mode="json")
    finally:
        ctx.close()
    assert out["eligibility"]["eligible"] and out["context"]["provenance"] == "synthetic_evaluation"
    assert out["context"]["dataset_label"] == "Sun’iy sinov ma’lumoti"
    assert out["method"]["method_id"] == "retail_daily_sync" and out["method"]["version"] == "1"
    queue = _table(out, "queue")
    assert len(queue) == 1
    card = queue[0]
    assert card["owners"] == "A,B,D" and card["d_pp"] == pytest.approx(8.0)
    assert card["selected_date"] == MOVE_DAY.isoformat() and card["attached_jumps"] == 3
    # the evidence recomputes the card: r from the two prices, medians of group and control, d
    evidence = _table(out, "evidence")
    for p in evidence:
        assert p["r"] == pytest.approx(100 * (p["price_after"] / p["price_before"] - 1))
        assert p["source_file_id"] == "f1" and p["source_line"] > 0
    group = [p["r"] for p in evidence if p["role"] == "group"]
    control = [p["r"] for p in evidence if p["role"] == "control"]
    assert median(group) - median(control) == pytest.approx(card["d_pp"])
    facts = {f["name"]: f["value"] for f in out["facts"]}
    assert (
        facts["cards"] == 1 and facts["single_jumps"] == 0 and facts["data_class"] == "synthetic_evaluation"
    )
    assert out["quality"]["exclusion_reasons"]["unknown_owner"] == 1
    assert any("Egasi ma’lum" in n for n in out["context"]["notes"])


def test_a_dataset_without_daily_shelf_prices_is_ineligible_not_empty_success(retail_snapshot: Path) -> None:
    ctx = fixture_context(str(retail_snapshot))
    try:
        out = retail_synchronization(
            ctx, RetailSyncRequest(dataset_id=DATASET)
        )  # the exchange registry fixture
    finally:
        ctx.close()
    assert not out.eligibility.eligible and "retail_shelf" in out.eligibility.reasons[0]
    assert all(t.rows == [] for t in out.tables)
    assert out.context.dataset_id == DATASET


def test_request_validation() -> None:
    with pytest.raises(ValueError):
        RetailSyncRequest(dataset_id=RETAIL, search_region=["s"], control_region=["s"])
    with pytest.raises(ValueError):
        RetailSyncRequest(dataset_id=RETAIL, control_region=["c"])


@pytest.fixture(scope="module")
def current_retail_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    path = _with_retail(tmp_path_factory.mktemp("retail_api") / "fixture.duckdb")
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(
            id=SNAPSHOT_ID,
            status="ready",
            code_version="test",
            inputs={"fixture": True},
            path=str(path),
            is_current=True,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[ana.snapshots.c.id],
                set_={"status": "ready", "path": str(path), "is_current": True},
            )
        )
    invalidate_cache()
    yield SNAPSHOT_ID
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == SNAPSHOT_ID).values(is_current=False))
    invalidate_cache()


def test_route_permissions_and_validation(client, users, current_retail_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["admin"])  # admin has no signals.read
    assert client.get(URL, params={"dataset_id": RETAIL}).status_code == 403
    users.login(client, ["analyst"])
    resp = client.get(URL, params={"dataset_id": RETAIL, "search_region": ["s"], "control_region": ["c"]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["snapshot_id"] == current_retail_snapshot and len(_table(body, "queue")) == 1
    assert client.get(URL, params={"dataset_id": "nope"}).status_code == 422
    assert client.get(URL, params={"dataset_id": RETAIL, "control_region": ["c"]}).status_code == 422
    receipts = client.get(URL, params={"dataset_id": RETAIL, "price_type": "receipt_line"})
    assert receipts.status_code == 200 and receipts.json()["title_uz"].endswith("(kunlik chek qatorlari)")
    assert client.get(URL, params={"dataset_id": RETAIL, "price_type": "range_min"}).status_code == 422


def test_loader_counts_exclusions_only_inside_the_requested_period(tmp_path: Path) -> None:
    from datetime import timedelta

    from xray.modules.screening.signals.retail_service import load_retail_prices

    path = _with_retail(tmp_path / "r.duckdb")
    con = duckdb.connect(str(path))
    first = con.execute(
        "SELECT min(obs_date) FROM obs.price_observations WHERE dataset_id = ?", [RETAIL]
    ).fetchone()
    assert first is not None
    con.execute(
        "UPDATE obs.price_observations SET eligible = false WHERE dataset_id = ? AND obs_date = ?",
        [RETAIL, first[0]],
    )
    con.execute(
        "UPDATE obs.price_observations SET eligible = false WHERE dataset_id = ? AND obs_date = ?",
        [RETAIL, MOVE_DAY],
    )
    # the shelf run's rows only: the receipt lines of the same dataset are another run
    shelf = "dataset_id = ? AND price_type = 'retail_shelf'"
    all_rows = con.execute(f"SELECT count(*) FROM obs.price_observations WHERE {shelf}", [RETAIL]).fetchone()
    per_day = con.execute(
        f"SELECT count(*) FROM obs.price_observations WHERE {shelf} AND obs_date = ?", [RETAIL, MOVE_DAY]
    ).fetchone()
    assert all_rows is not None and per_day is not None
    frame, excluded = load_retail_prices(con, RetailSyncRequest(dataset_id=RETAIL))
    assert len(frame) == all_rows[0] - 2 * per_day[0] and excluded == {"not_eligible": 2 * per_day[0]}
    # from the move day on: the first day lies in the history window, read as input but not counted as excluded
    _, in_period = load_retail_prices(
        con, RetailSyncRequest(dataset_id=RETAIL, date_from=MOVE_DAY - timedelta(0))
    )
    assert in_period == {"not_eligible": per_day[0]}
    con.close()


def test_receipt_lines_are_a_separate_run_with_the_sample_limitation(retail_snapshot: Path) -> None:
    ctx = fixture_context(str(retail_snapshot))
    shelf = retail_synchronization(ctx, RetailSyncRequest(dataset_id=RETAIL)).model_dump(mode="json")
    receipts = retail_synchronization(
        ctx, RetailSyncRequest(dataset_id=RETAIL, price_type="receipt_line")
    ).model_dump(mode="json")
    # one price type per run: each reads only its own rows, never both
    assert shelf["source_refs"][0]["filters"]["price_type"] == "retail_shelf"
    assert receipts["source_refs"][0]["filters"]["price_type"] == "receipt_line"
    assert receipts["quality"]["eligible_observations"] == shelf["quality"]["eligible_observations"]
    assert all(e["source_file_id"] == "receipts.csv" for e in _table(receipts, "evidence"))
    assert all(e["source_file_id"] != "receipts.csv" for e in _table(shelf, "evidence"))
    assert len(_table(receipts, "queue")) == len(_table(shelf, "queue")) == 1
    # the class and the sample limitation are carried
    assert receipts["context"]["provenance"] == shelf["context"]["provenance"]
    assert receipts["title_uz"].endswith("(kunlik chek qatorlari)")
    notes = " ".join(receipts["context"]["notes"])
    assert "census" in notes and "namuna" in notes and "chek qatorlari (receipt_line)" in notes
    assert any("census" in x for x in receipts["quality"]["limitations"])
    assert not any("census" in x for x in shelf["quality"]["limitations"])
