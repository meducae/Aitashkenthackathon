"""Conditional one-month price scenario: the formula on a hand-worked case, the chosen seller's internal change,
every historical-step branch, the no-price exclusion, the base classes allowed and their labels, determinism."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any

import duckdb
import pandas as pd
import pytest
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from xray.db.schema import ana
from xray.warehouse.access import invalidate_cache
from xray.warehouse.testing import build_fixture_snapshot

API = "/api/v1/simulation/price-scenario"
SNAPSHOT_ID = "snp_price_scenario"
DAYS = [d.date() for d in pd.bdate_range("2026-11-02", "2026-11-30")]
AS_OF = DAYS[-1]


def _alternating(step: float, n: int) -> list[float]:
    """10 000 and 10 000 x (1 + step) alternating, ending at 10 000 on the last day."""
    out = [10_000.0 if (n - 1 - i) % 2 == 0 else 10_000.0 * (1 + step) for i in range(n)]
    assert out[-1] == 10_000.0
    return out


def _prices() -> dict[str, list[tuple[date, float]]]:
    n = len(DAYS)
    flat_two_moves = [10_000.0] * n
    flat_two_moves[3] = 10_100.0  # up and back: two non-zero moves only
    return {
        "A": list(zip(DAYS, _alternating(0.01, n), strict=True)),  # median |r| about 1 %
        "B": list(zip(DAYS, _alternating(0.002, n), strict=True)),  # about 0.2 %
        "C": list(zip(DAYS, flat_two_moves, strict=True)),
        "D": list(zip(DAYS[:-1], [10_000.0] * (n - 1), strict=True)),  # no price on the base day
    }


def _edge_prices() -> dict[str, list[tuple[date, float]]]:
    n = len(DAYS)
    three = [10_000.0] * n
    three[3] = 10_100.0  # up and back: two moves
    three[-1] = 10_100.0  # and a third on the last day
    gap = [10_000.0] * 6 + [10_100.0, 10_000.0] + [10_100.0] * (n - 8)
    zero = [10_000.0] * (n - 1) + [0.0]
    return {
        "E": list(zip(DAYS, three, strict=True)),
        # day 5 missing: the move across it is not a daily step, leaving two moves
        "G": [(d, v) for i, (d, v) in enumerate(zip(DAYS, gap, strict=True)) if i != 5],
        "Z": list(zip(DAYS, zero, strict=True)),  # a zero price is never a base
    }


def _insert(
    con: duckdb.DuckDBPyConnection,
    dataset: str,
    data_class: str,
    prices: dict[str, list[tuple[date, float]]] | None = None,
) -> None:
    con.execute(
        "INSERT INTO meta.datasets (dataset_id, source_id, label, provenance, observation_kind, rows, notes) "
        "VALUES (?, 'test', ?, ?, 'exchange_price_range', 0, '{}')",
        [dataset, f"{dataset} (test)", data_class],
    )
    line = 0
    for entity, rows in (prices or _prices()).items():
        for d, price in rows:
            line += 1
            con.execute(
                "INSERT INTO obs.price_observations (dataset_id, data_class, source_id, observation_id, obs_date, "
                "freq, entity_id, product_id, product_key, spec_label, market_type, price_type, price, price_value, "
                "currency, unit, price_unit_label, reliability_state, eligible, _file_id, _line) VALUES (?, ?, "
                "'test', ?, ?, 'day', ?, 'sugar', 'sugar~t', 'shakar', 'exchange', 'range_min', ?, ?, 'UZS', 't', "
                "'so‘m/t', 'accepted', true, 'f.csv', ?)",
                [dataset, data_class, f"{dataset}:{line}", d, entity, price, price, line],
            )


@pytest.fixture(scope="module")
def current_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    path = tmp_path_factory.mktemp("price_scenario") / "fixture.duckdb"
    build_fixture_snapshot(path)
    con = duckdb.connect(str(path))
    _insert(con, "ex_open", "observed_public")
    _insert(con, "six_store_test", "synthetic_evaluation")
    _insert(con, "sim_copy", "simulation_output")
    _insert(con, "ex_edge", "observed_public", _edge_prices())
    con.close()
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(
            id=SNAPSHOT_ID, status="ready", code_version="test", inputs={}, path=str(path), is_current=True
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


def _post(client, **body: Any):  # type: ignore[no-untyped-def]
    payload = {"dataset_id": "ex_open", "product_key": "sugar~t", "price_type": "range_min", **body}
    return client.post(API, json=payload)


def _entities(result: dict) -> dict[str, dict]:
    t = next(t for t in result["tables"] if t["name"] == "entities")
    names = [c["name"] for c in t["columns"]]
    return {r[0]: dict(zip(names, r, strict=True)) for r in t["rows"]}


def test_hand_worked_case_and_internal_change_of_the_chosen_seller(
    client, users, current_snapshot: str
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = _post(
        client, fx_pct=10, local_cost_pct=5, internal_pct=2, chosen_entity_id="A", import_share_pct=30
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    rows = _entities(body)
    # 10 000 x (1 + (0.3 x 10 + 0.7 x 5 + 2) / 100) = 10 850; the others without the internal 2 %: 10 650
    assert rows["A"]["scenario_price"] == pytest.approx(10_850.0) and rows["A"]["internal_applied"]
    assert rows["B"]["scenario_price"] == pytest.approx(10_650.0) and not rows["B"]["internal_applied"]
    assert rows["C"]["status"] == "applied" and rows["C"]["diff_pct"] == pytest.approx(6.5)
    assert rows["D"]["status"] == "no_price_on_day" and rows["D"]["scenario_price"] is None
    facts = {f["name"]: f["value"] for f in body["facts"]}
    assert (
        facts["covered"] == 3
        and facts["entities"] == 4
        and facts["scenario_data_class"] == "simulation_output"
    )
    assert facts["mean_scenario"] == pytest.approx((10_850 + 2 * 10_650) / 3)
    assert body["context"]["provenance"] == "observed_public" and body["context"]["dataset_id"] == "ex_open"
    assert (
        "minimal narx" in body["context"]["dataset_label"] and "sotuvchi" in body["context"]["dataset_label"]
    )
    notes = " ".join(body["context"]["notes"])
    assert "rasmiy inflyatsiya emas" in notes and "prognoz emas" in notes and "chakana narx emas" in notes
    assumptions = {r[0]: r for r in next(t for t in body["tables"] if t["name"] == "assumptions")["rows"]}
    assert (
        assumptions["import_share_pct"][1] == pytest.approx(30.0)
        and "faraz" in assumptions["import_share_pct"][3]
    )
    lookback = next(t for t in body["tables"] if t["name"] == "lookback")["rows"]
    assert len(lookback) == len(DAYS) and lookback[-1][4] > 0 and lookback[-1][2] == "observed_public"
    again = _post(
        client, fx_pct=10, local_cost_pct=5, internal_pct=2, chosen_entity_id="A", import_share_pct=30
    )
    assert (
        again.json()["tables"] == body["tables"] and again.json()["facts"] == body["facts"]
    )  # deterministic


def test_historical_step_branches(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    body = _post(client, local_cost_pct=0.5, import_share_pct=30, use_history_threshold=True).json()
    rows = _entities(body)  # modelled change 0.7 x 0.5 = 0.35 %
    assert (
        rows["A"]["status"] == "below_threshold_kept"
        and rows["A"]["scenario_price"] == rows["A"]["base_price"]
    )
    assert rows["A"]["threshold_pct"] == pytest.approx(1.0, rel=0.02)
    assert rows["B"]["status"] == "applied" and rows["B"]["scenario_price"] == pytest.approx(10_035.0)
    assert rows["C"]["status"] == "insufficient_history" and rows["C"]["scenario_price"] is None
    assert rows["C"]["history_moves"] == 2 and any("kamida 3" in r for r in body["eligibility"]["reasons"])
    # a kept price is a result, not an exclusion; sellers without a result are
    assert body["quality"]["exclusion_reasons"] == {"insufficient_history": 1, "no_price_on_day": 1}
    assert body["quality"]["coverage"]["status_counts"]["below_threshold_kept"] == 1


def test_base_classes_defaults_and_validation(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    synthetic = _post(client, dataset_id="six_store_test", fx_pct=10).json()
    assert synthetic["context"]["provenance"] == "synthetic_evaluation"
    assert synthetic["context"]["dataset_label"].startswith("Sun’iy sinov ma’lumoti")
    assert any("Sun’iy sinov" in n for n in synthetic["context"]["notes"])
    assert not any("chakana narx emas" in n for n in synthetic["context"]["notes"])  # not exchange prices
    assert "sun’iy sinov" in synthetic["eligibility"]["requirements"]["base"]
    refused = _post(client, dataset_id="sim_copy")
    assert refused.status_code == 422 and "base_class_not_allowed" in refused.text
    # the default import share is the active parameter set's record
    params = client.get("/api/v1/simulation/parameters").json()
    share = next(p for p in params["parameters"] if p["name"] == "import_share")["value"]
    default = _post(client, fx_pct=10).json()
    assert {f["name"]: f["value"] for f in default["facts"]}["import_share_pct"] == pytest.approx(100 * share)
    assert _post(client, internal_pct=2).status_code == 422  # internal change needs a chosen seller
    assert _post(client, chosen_entity_id="Z").status_code == 422
    assert _post(client, as_of="2026-11-27").json()["params"]["as_of"] == "2026-11-27"
    client.cookies.clear()
    assert _post(client).status_code in (401, 403)  # no session: refused


def test_threshold_boundaries_gaps_and_zero_prices(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    edge = {"dataset_id": "ex_edge", "import_share_pct": 0, "use_history_threshold": True}
    body = _post(client, **edge, local_cost_pct=0).json()
    rows = _entities(body)
    # exactly three moves give a threshold; no change at all keeps the price
    assert rows["E"]["history_moves"] == 3 and rows["E"]["status"] == "below_threshold_kept"
    assert rows["G"]["history_moves"] == 2 and rows["G"]["status"] == "insufficient_history"
    assert rows["Z"]["status"] == "no_price_on_day"  # the zero price on the base day is not a base
    assert body["quality"]["exclusion_reasons"] == {"no_price_on_day": 1, "insufficient_history": 1}
    assert body["quality"]["coverage"]["status_counts"]["below_threshold_kept"] == 1
    assert any(
        "taxminiy" in n and "0,01 % dan oshmagan harakatlar hisobga olinmaydi" in n
        for n in body["context"]["notes"]
    )
    # a modelled change equal to the threshold is applied (the rule keeps only strictly smaller changes)
    # the table rounds for display: the exact threshold is the median of E's moves, two of them +1 %
    threshold = 100.0 * (10_100.0 / 10_000.0 - 1.0)
    assert rows["E"]["threshold_pct"] == pytest.approx(threshold)
    at = _entities(_post(client, **edge, local_cost_pct=threshold).json())["E"]
    assert at["status"] == "applied" and at["scenario_price"] == pytest.approx(
        10_100.0 * (1 + threshold / 100)
    )


def test_as_of_and_positive_prices(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    earlier = _post(client, as_of=DAYS[-2].isoformat(), chosen_entity_id="A").json()
    rows = _entities(earlier)
    assert all(r["status"] == "applied" for r in rows.values())  # D has a price on that day
    assert rows["A"]["base_price"] == pytest.approx(10_100.0)  # the day's price, later ones ignored
    lookback = next(t for t in earlier["tables"] if t["name"] == "lookback")["rows"]
    assert lookback[-1][0] == DAYS[-2].isoformat()
    saturday = _post(client, as_of="2026-11-28").json()
    assert {r["status"] for r in _entities(saturday).values()} == {"no_price_on_day"}
    assert saturday["eligibility"]["eligible"] is False
    # the summed change of the chosen seller would make its price negative
    refused = _post(client, fx_pct=-90, local_cost_pct=-90, internal_pct=-90, chosen_entity_id="A")
    assert refused.status_code == 422 and "scenario_price_not_positive" in refused.text
    assert _post(client, fx_pct=-90, local_cost_pct=-90).status_code == 200
