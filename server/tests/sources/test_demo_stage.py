"""The builder's demo stage (decision 53, warehouse/build/demo.py) with the registered generators: each runs, is
deterministic, is labelled «Namuna ma’lumot», class synthetic_evaluation, and is listed in meta.dataset_demo."""

from __future__ import annotations

import pytest

from xray.modules.sources.catalog import DEMO_CLASS, DEMO_GENERATORS, DEMO_LABEL
from xray.warehouse.build import demo


def test_the_registry_is_valid() -> None:
    demo.validate(DEMO_GENERATORS)
    # the final keeps only the retail sample (/chakana by URL); intl.benchmark_demo was removed (PRODUCT.md)
    assert {g.id for g in DEMO_GENERATORS} == {"fiscal.retail_demo"}


@pytest.mark.parametrize("generator", DEMO_GENERATORS, ids=lambda g: g.id)
def test_each_generator_is_deterministic_and_labelled(generator: demo.DemoGenerator) -> None:
    first = demo.check_generator(generator)
    assert first == demo.check_generator(generator)  # the same snapshot twice
    assert "meta.dataset_demo" in first and "meta.datasets" in first


def test_the_stage_registers_every_demo_dataset_as_labelled_synthetic_data() -> None:
    import duckdb

    from xray.warehouse.build.snapshot import _load_dimensions
    from xray.warehouse.contract import create_contract_tables

    con = duckdb.connect(":memory:")
    create_contract_tables(con)
    _load_dimensions(con)
    written, stats = demo.run(con, DEMO_GENERATORS, demo.FALLBACK_ANCHOR)
    assert all(stats[g.id]["status"] == "ok" for g in DEMO_GENERATORS), stats
    ids = {d.dataset_id for d in written}
    assert ids == {d.id for g in DEMO_GENERATORS for d in g.datasets}
    rows = con.execute("SELECT dataset_id, provenance, notes FROM meta.datasets ORDER BY 1").fetchall()
    assert {r[0] for r in rows} == ids
    assert all(r[1] == DEMO_CLASS and DEMO_LABEL in r[2] for r in rows)
    assert set(demo.demo_datasets(con)) == ids
    classes = con.execute("SELECT DISTINCT data_class FROM obs.price_observations").fetchall()
    assert classes in ([], [(DEMO_CLASS,)])  # never mixed with observed data


def test_every_context_of_a_demo_dataset_carries_the_demo_flag() -> None:
    """Decision 53: the flag comes from the dataset, so a module that builds its own context (retail, DNA, explanation,
    observations) cannot leave a demo dataset unbadged. Never set for observed data or the organizer's sample."""
    from xray.core.schemas import DataContext, Provenance

    def ctx(dataset_id: str, provenance: Provenance) -> DataContext:
        return DataContext(dataset_id=dataset_id, dataset_label=dataset_id, provenance=provenance)

    synthetic = Provenance.synthetic_evaluation
    for d in (d for g in DEMO_GENERATORS for d in g.datasets):
        assert ctx(d.id, synthetic).demo, d.id
    assert ctx("demo_fiscal", synthetic).demo  # fiscal's /cheklar sample
    assert not ctx("uzex_registry_sample", synthetic).demo
    assert not ctx("demo_retail", Provenance.observed_public).demo  # never on observed data
    assert not ctx("retail_authorized_export", Provenance.observed_authorized).demo
