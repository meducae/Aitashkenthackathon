"""Entry suggestions are answerable as asked: the dataset's own price type, enterprises only on seller-level data, a
product with at least two observed periods (the one with the most), Latin labels. The phrasing rules use the
catalogue contract models with invented products and counts; coverage, the min/max pair and the cache run on the real
fixture snapshot (DuckDB) with the real catalogue service."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import duckdb
import pytest

from xray.contracts.observations import (
    RANGE_PAIR,
    ObservationDatasetOut,
    ObservationPriceType,
    ObservationProductKey,
)
from xray.core.schemas import Provenance
from xray.modules.analyst import suggestions as module
from xray.modules.analyst.suggestions import (
    Coverage,
    best_product,
    price_phrase,
    product_label,
    snapshot_coverage,
    suggestions,
)
from xray.modules.observations import service as observations
from xray.warehouse.testing import build_fixture_snapshot

QUOTE = ObservationPriceType(
    price_type="exchange_quote", label_uz="Birja kotirovkasi (joriy narx)", primary=True
)
RANGE = ObservationPriceType(price_type="range", label_uz="Narx oralig‘i (minimal – maksimal)", primary=True)


def dataset(
    dataset_id: str, entity_level: str, price_type: ObservationPriceType, *keys: tuple[str, str]
) -> ObservationDatasetOut:
    return ObservationDatasetOut(
        dataset_id=dataset_id,
        label=f"To‘plam {dataset_id}",
        data_class=Provenance.observed_public,
        market_type="exchange",
        entity_level=entity_level,  # type: ignore[arg-type]
        geography="national",
        freq="week",
        product_keys=[ObservationProductKey(product_key=k, label=label) for k, label in keys],
        price_types=[price_type],
        price_unit_label=None,
        coverage_start=date(2026, 10, 5),
        coverage_end=date(2026, 11, 16),
        source_url=None,
    )


def cov(periods: int) -> Coverage:
    return Coverage(observations=periods, periods=periods, start=date(2026, 10, 19), end=date(2026, 11, 16))


def test_quotes_are_asked_as_quotes_and_the_best_covered_product_is_chosen() -> None:
    quotes = dataset(
        "quotes",
        "product",
        QUOTE,
        ("cement~a", "Portlandsement · Портландцемент PS II/A-O 42,5H"),
        ("cement~b", "Sement M400 · Цемент М400"),
        ("cement~c", "Sement M500"),
    )
    counts = {
        ("quotes", "cement~a", "exchange_quote"): cov(1),  # one observation in the window: never suggested
        ("quotes", "cement~b", "exchange_quote"): cov(4),
        ("quotes", "cement~c", "exchange_quote"): cov(3),
    }
    [first, *_rest] = suggestions(frozenset({"signals.read"}), [quotes], counts)
    assert first.state.product_keys == ["cement~b"]
    assert first.state.period_start == date(2026, 10, 19) and first.state.period_end == date(2026, 11, 16)
    assert first.question.startswith("Sement M400: ")
    assert "birja kotirovkasi (joriy narx)" in first.question
    assert "minimal" not in first.question and "korxona" not in first.question
    assert not any("signal" in s.question for s in suggestions(frozenset({"signals.read"}), [quotes], counts))


def test_enterprises_and_ranges_only_where_the_data_has_them() -> None:
    sellers = dataset("sellers", "seller", RANGE, ("sugar~x", "Shakar"))
    counts = {("sellers", "sugar~x", "range"): cov(6)}
    [dynamics, signals, *_rest] = suggestions(frozenset({"signals.read"}), [sellers], counts)
    assert "minimal – maksimal" in dynamics.question and "korxonalarda" in dynamics.question
    assert "signallarini" in signals.question


def test_no_product_with_two_periods_means_no_suggestion() -> None:
    thin = dataset("thin", "product", QUOTE, ("a", "A"), ("b", "B"))
    counts = {("thin", "a", "exchange_quote"): cov(1)}
    answerable = [s for s in suggestions(frozenset(), [thin], counts) if not s.requires]
    assert answerable == []


def test_labels_are_latin_without_repeats() -> None:
    def label(text: str) -> str:
        return product_label(ObservationProductKey(product_key="k", label=text))

    assert label("Olma · Olma") == "Olma"
    assert label("Portlandsement · Портландцемент PS II/A-O 42,5H (qoplarda)") == "Portlandsement"
    assert (
        label("Dizel yoqilg‘isi · Dizel yoqilg‘isi EVRO-L II K-4-SSDF")
        == "Dizel yoqilg‘isi EVRO-L II K-4-SSDF"
    )
    assert label("Цемент") is None  # nothing Latin: no name, so best_product never offers it
    labelled = ObservationProductKey(
        product_key="k",
        label="Portlandsement PS II/A-O 42,5N (qoplarda)",
        source_label="Портландцемент PS II/A-O 42,5H (qoplarda)",
        label_basis="transliteration",
    )
    assert (
        product_label(labelled) == "Portlandsement PS II/A-O 42,5N (qoplarda)"
    )  # the source text stays evidence


def test_a_product_without_a_latin_name_is_not_offered() -> None:
    quotes = dataset("q", "product", QUOTE, ("a", "Цемент"), ("b", "Sement M400"))
    counts = {("q", "a", "exchange_quote"): cov(9), ("q", "b", "exchange_quote"): cov(2)}
    found = best_product(quotes, counts)
    assert found is not None and found[0].product_key == "b"


def test_price_phrase_keeps_a_leading_acronym() -> None:
    assert price_phrase(QUOTE) == "birja kotirovkasi (joriy narx)"
    assert price_phrase(
        ObservationPriceType(price_type="x", label_uz="SIAT o‘rtacha narxi", primary=True)
    ) == ("SIAT o‘rtacha narxi")


def test_the_synthetic_question_needs_a_series_to_compare() -> None:
    sample = dataset("sample", "seller", QUOTE, ("a", "A"), ("b", "B")).model_copy(
        update={"data_class": Provenance.synthetic_evaluation}
    )
    thin = {("sample", "a", "exchange_quote"): cov(1)}
    assert not [s for s in suggestions(frozenset({"signals.read"}), [sample], thin) if not s.requires]
    enough = {("sample", "b", "exchange_quote"): cov(2)}
    [offered] = [s for s in suggestions(frozenset({"signals.read"}), [sample], enough) if not s.requires]
    assert "Sintetik baholash" in offered.question and offered.state.dataset_id == "sample"


def test_demo_data_is_asked_only_where_no_real_dataset_answers() -> None:  # README decision 53
    real = dataset("quotes", "product", QUOTE, ("cement~a", "Sement M400"))
    synthetic = {"data_class": Provenance.synthetic_evaluation}
    demo_quotes = dataset("demo_quotes", "product", QUOTE, ("cement~d", "Sement M500")).model_copy(
        update=synthetic
    )
    demo_retail = dataset("demo_retail", "product", QUOTE, ("flour~d", "Un")).model_copy(
        update={**synthetic, "market_type": "retail"}
    )
    catalog = [real, demo_quotes, demo_retail]
    counts = {
        ("quotes", "cement~a", "exchange_quote"): cov(4),
        ("demo_quotes", "cement~d", "exchange_quote"): cov(
            6
        ),  # better covered, still not chosen over real data
        ("demo_retail", "flour~d", "exchange_quote"): cov(5),
    }
    demo = frozenset({"demo_quotes", "demo_retail"})
    offered = {
        s.state.dataset_id: s for s in suggestions(frozenset(), catalog, counts, demo) if not s.requires
    }
    assert set(offered) == {"quotes", "demo_retail"}  # real quotes answer; no real retail dataset does
    assert not offered["quotes"].demo and offered["demo_retail"].demo  # the screen badges it
    # a real dataset that cannot answer (one observed period) leaves its question to the demo
    thin = {**counts, ("quotes", "cement~a", "exchange_quote"): cov(1)}
    offered = {s.state.dataset_id: s for s in suggestions(frozenset(), catalog, thin, demo) if not s.requires}
    assert set(offered) == {"demo_quotes", "demo_retail"} and all(s.demo for s in offered.values())


def test_the_snapshot_names_its_demo_datasets(tmp_path: Path) -> None:
    path = tmp_path / "demo.duckdb"
    build_fixture_snapshot(path)
    with duckdb.connect(str(path)) as con:
        assert module.demo_datasets(con) == frozenset()
        con.execute("INSERT INTO meta.dataset_demo VALUES ('fixture_registry', 'test', '1', '0')")
        assert module.demo_datasets(con) == {"fixture_registry"}
        con.execute("DROP TABLE meta.dataset_demo")
        assert module.demo_datasets(con) == frozenset()  # a snapshot built before the table existed


# ------------------------------------------------------------------------------------- the real fixture snapshot

DAILY = "fixture_uzex_daily"  # min/max range series of sellers (range_min and range_max rows)


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, duckdb.DuckDBPyConnection]]:
    path = tmp_path_factory.mktemp("suggestions") / "fixture.duckdb"
    build_fixture_snapshot(path)
    con = duckdb.connect(str(path), read_only=True)
    yield path, con
    con.close()


def _periods(
    con: duckdb.DuckDBPyConnection, dataset_id: str, price_type: str
) -> dict[str, tuple[int, date, date]]:
    rows = con.execute(
        "SELECT product_key, count(DISTINCT obs_date), min(obs_date), max(obs_date) FROM obs.price_observations "
        "WHERE dataset_id = ? AND price_type = ? AND eligible GROUP BY 1",
        [dataset_id, price_type],
    ).fetchall()
    return {r[0]: (int(r[1]), r[2], r[3]) for r in rows}


def test_coverage_counts_a_min_max_pair_as_the_catalogue_range_type(snapshot) -> None:  # type: ignore[no-untyped-def]
    _path, con = snapshot
    coverage = snapshot_coverage(con)
    assert not {k for k in coverage if k[2] in ("range_min", "range_max")}
    expected = _periods(con, DAILY, "range_min")
    assert expected  # the fixture has range series
    for product_key, (periods, start, end) in expected.items():
        got = coverage[(DAILY, product_key, RANGE_PAIR)]
        assert (got.periods, got.start, got.end) == (periods, start, end)
    [daily] = [d for d in observations.datasets(con) if d.dataset_id == DAILY]
    assert next(t for t in daily.price_types if t.primary).price_type == RANGE_PAIR


def test_a_real_range_dataset_is_asked_as_a_range_of_its_best_covered_product(snapshot) -> None:  # type: ignore[no-untyped-def]
    _path, con = snapshot
    # The fixture's datasets are synthetic; this one is reclassified here only to reach the exchange phrasing.
    daily = next(d for d in observations.datasets(con) if d.dataset_id == DAILY).model_copy(
        update={"data_class": Provenance.observed_public}
    )
    [first, signals, *_rest] = suggestions(frozenset({"signals.read"}), [daily], snapshot_coverage(con))
    expected = _periods(con, DAILY, "range_min")
    most = max(n for n, _s, _e in expected.values())
    [key] = first.state.product_keys
    periods, start, end = expected[key]
    assert periods == most >= 2
    assert (first.state.period_start, first.state.period_end) == (start, end)
    product = next(p for p in daily.product_keys if p.product_key == key)
    assert str(product_label(product)) in first.question
    assert "narx oralig‘i (minimal – maksimal)" in first.question
    assert "korxonalarda" in first.question and daily.entity_level == "seller"
    assert signals.state.product_keys == [key]


def test_the_catalogue_is_read_once_per_snapshot(snapshot, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    path, _con = snapshot
    import xray.warehouse.access as access

    opened: list[str] = []

    def counting_open(snapshot_id: str, file: str):  # type: ignore[no-untyped-def]
        opened.append(snapshot_id)
        return duckdb.connect(file, read_only=True).cursor()

    monkeypatch.setattr(access, "open_snapshot", counting_open)
    module._snapshot_catalog.cache_clear()
    first = module._snapshot_catalog("snp_a", str(path))
    assert module._snapshot_catalog("snp_a", str(path)) is first
    module._snapshot_catalog("snp_b", str(path))  # another snapshot is read on its own
    assert opened == ["snp_a", "snp_b"]
    module._snapshot_catalog.cache_clear()
