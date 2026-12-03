"""A run's price unit for labels (results, compare, paths, consumer impact): the summary's unit, else the one unit a
parameter set gives its products' price levels, else so‘m/birlik; quantities follow the price unit."""

from xray.modules.simulation.results import GENERIC_PRICE_UNIT, quantity_unit, row_unit, unit_for_products


def test_unit_for_products_takes_the_one_shared_unit_else_the_generic_unit() -> None:
    records = [
        {"name": "price_level", "unit": "so‘m/birlik"},
        {"name": "price_level:shakar", "unit": "so‘m/kg"},
        {"name": "price_level:un", "unit": "so‘m/kg"},
    ]
    assert unit_for_products(records, ["shakar"]) == "so‘m/kg"
    assert unit_for_products(records, ["shakar", "un"]) == "so‘m/kg"
    # guruch has no level of its own: the generic level's unit differs, so the label stays generic
    assert unit_for_products(records, ["shakar", "guruch"]) == GENERIC_PRICE_UNIT
    assert unit_for_products([], ["shakar"]) == GENERIC_PRICE_UNIT


def test_quantity_unit_follows_the_price_unit_and_row_unit_reads_the_summary() -> None:
    assert quantity_unit("so‘m/kg") == "kg"
    assert quantity_unit("so‘m/birlik") == "birlik"
    assert quantity_unit("UZS") == "birlik"
    assert row_unit({"summary": {"unit": "so‘m/kg"}}) == "so‘m/kg"
    assert row_unit({"summary": {}}) == row_unit({}) == GENERIC_PRICE_UNIT
