"""accept06's B3: /narx-izohi showed SIAT sugar in so‘m/t while /monitoring shows so‘m/kg. A stored run reads in the
series' published unit (observations/units.py): only base_price and unit_label change; an exchange run stays per t."""

from __future__ import annotations

from datetime import date

import duckdb

from xray.contracts.dna import ExplanationOut
from xray.core.schemas import DataContext, Provenance
from xray.modules.explanation.service import in_published_unit


def _snapshot() -> duckdb.DuckDBPyConnection:
    """Only the columns the unit lookup reads: SIAT publishes sugar per kg; uzex.uz has no reference series."""
    con = duckdb.connect(":memory:")
    con.execute("CREATE SCHEMA obs")
    con.execute("CREATE SCHEMA ref")
    con.execute(
        "CREATE TABLE obs.price_observations (dataset_id VARCHAR, product_key VARCHAR, unit VARCHAR, "
        "market_type VARCHAR, _file_id VARCHAR, _line INTEGER)"
    )
    con.execute("CREATE TABLE ref.observations (series_id VARCHAR, _file_id VARCHAR, _line INTEGER)")
    con.execute("CREATE TABLE ref.series (series_id VARCHAR, unit VARCHAR)")
    con.execute(
        "INSERT INTO obs.price_observations VALUES ('siat_3780', 'sugar~66', 't', 'retail', 'f1', 42)"
    )
    con.execute(
        "INSERT INTO obs.price_observations VALUES ('uzex_monitoring', 'sugar~77', 't', 'exchange', 'f2', 7)"
    )
    con.execute("INSERT INTO ref.observations VALUES ('siat_3780:073', 'f1', 42)")
    con.execute("INSERT INTO ref.series VALUES ('siat_3780:073', 'so‘m/kg')")
    return con


def _run(dataset_id: str, product_key: str, provenance: Provenance, base: float) -> ExplanationOut:
    return ExplanationOut.model_construct(
        id="r",
        context=DataContext(dataset_id=dataset_id, dataset_label=dataset_id, provenance=provenance),
        product_key=product_key,
        event_start=date(2026, 9, 1),
        event_end=date(2026, 10, 1),
        base_price=base,
        unit_label="so‘m/t",
    )


def test_a_stored_siat_sugar_run_reads_per_kilogram() -> None:
    out = in_published_unit(
        _run("siat_3780", "sugar~66", Provenance.aggregated_observations, 12211000.0), _snapshot()
    )
    assert (out.base_price, out.unit_label) == (12211.0, "so‘m/kg")


def test_an_exchange_run_stays_per_tonne() -> None:
    run = _run("uzex_monitoring", "sugar~77", Provenance.observed_public, 11515999.0)
    out = in_published_unit(run, _snapshot())
    assert (out.base_price, out.unit_label) == (11515999.0, "so‘m/t")


def test_without_a_snapshot_the_run_reads_as_stored() -> None:
    run = _run("siat_3780", "sugar~66", Provenance.aggregated_observations, 12211000.0)
    assert in_published_unit(run, None) is run
