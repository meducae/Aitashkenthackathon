"""stat.gov.kz T-15-03-M adapter and the unit rules: grids built here, and the committed real files."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from xray.modules.intl import units
from xray.modules.intl.adapters import FILE_KINDS, kz_stat, parse_for_ingest
from xray.modules.intl.testing import KZ_FILES

TITLE = "Розничные цены на основные продовольственные товары в Республике Казахстан в октябре 2026 года"


def grid(*items: list[object], header: list[object] | None = None) -> list[list[object]]:
    return [
        [TITLE],
        [None, "в теңге за килограмм"],
        header or ["", "Республика Казахстан", "Астана", "Алматы"],
        *items,
        ["Примечание: ...", None, None, None],
    ]


def test_grid_period_units_and_missing_cells() -> None:
    table = kz_stat.parse_grid(
        grid(
            ["Сахар-песок", 451, 439, "423"],
            ["Масло подсолнечное, литр", 1000, "1 010,5", "..."],
            ["Яйца 1 категория, десяток", 700, "-", "х"],
            ["Чай черный, 100 грамм", 600, 610, 620],
            ["Уголь, тонна", 30000, 31000, 32000],
        )
    )
    assert table.period == date(2026, 10, 1)
    assert table.unit_header == "в теңге за килограмм"
    by = {(r.item, r.geography_id): r for r in table.rows}
    sugar = by[("Сахар-песок", "kz-astana")]
    assert (sugar.price, sugar.unit.comparison_unit, sugar.unit.quantity) == (Decimal(439), "kg", Decimal(1))
    assert sugar.observation_id == "2026-10-01:kz-astana:4" and sugar.line == 4
    assert by[("Сахар-песок", "kz")].geography_level == "national"
    oil = by[("Масло подсолнечное, литр", "kz-astana")]
    assert (oil.price, oil.unit.comparison_unit) == (Decimal("1010.5"), "l")
    eggs = by[("Яйца 1 категория, десяток", "kz")]
    assert (eggs.unit.comparison_unit, eggs.unit.quantity) == ("pcs", Decimal(10))
    tea = by[("Чай черный, 100 грамм", "kz-almaty")]
    assert (tea.unit.comparison_unit, tea.unit.quantity) == ("kg", Decimal("0.100"))
    # "...", "-" and "х" are never prices; a unit we do not convert is reported, not guessed.
    assert ("Масло подсолнечное, литр", "kz-almaty") not in by
    assert ("Яйца 1 категория, десяток", "kz-astana") not in by
    assert table.missing_cells == 3
    assert [(e.code, e.line) for e in table.errors] == [("unknown_unit", 8)]
    assert table.items == 5


def test_grid_rejects_unknown_geography_and_bad_values() -> None:
    table = kz_stat.parse_grid(
        grid(["Сахар-песок", "abc", 0, 1], header=["", "Республика Казахстан", "Астана", "Новый город"])
    )
    codes = sorted(e.code for e in table.errors)
    assert codes == ["invalid_value", "non_positive_price", "unknown_geography"]
    assert table.rows == []


def test_non_finite_cells_are_invalid_values() -> None:
    table = kz_stat.parse_grid(grid(["Сахар-песок", "nan", "Infinity", float("inf")]))
    assert [e.code for e in table.errors] == ["invalid_value"] * 3 and table.rows == []


def test_grid_without_title_or_period_is_a_file_error() -> None:
    assert [e.code for e in kz_stat.parse_grid([["Другая таблица"]]).errors] == ["missing_title"]
    no_period = [[TITLE.replace("в октябре 2026 года", "")]]
    assert [e.code for e in kz_stat.parse_grid(no_period).errors] == ["missing_period"]


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ("Масло подсолнечное, литр", ("l", Decimal(1))),
        ("Яйца 1 категория, десяток", ("pcs", Decimal(10))),
        ("Кофе растворимый, 350 грамм", ("kg", Decimal("0.350"))),
        ("Мука, 2 кг", ("kg", Decimal(2))),
        ("Кефир, 900 мл", ("l", Decimal("0.900"))),
        ("Сок яблочный, 1 л", ("l", Decimal(1))),
        ("Сыр твердый, 900 гр", ("kg", Decimal("0.900"))),
        ("Молоко 2,2-2,5% жирности, литр", ("l", Decimal(1))),
        ("Кефир 2,5% жирности", ("kg", Decimal(1))),  # a decimal comma is not a unit separator
        ("Сахар-песок", ("kg", Decimal(1))),  # the table's unit
    ],
)
def test_item_units(item: str, expected: tuple[str, Decimal]) -> None:
    unit = units.item_unit(item, units.table_unit("в теңге за килограмм"))
    assert unit is not None and (unit.comparison_unit, unit.quantity) == expected


@pytest.mark.parametrize(
    "item",
    [
        "Уголь, тонна",
        "Дрова, куб м",
        "Парацетамол, 10 таблеток",
        "Витамин, 500 мг",
        "Вода, бутылка",
        "Чай, 25 пакетиков",
    ],
)
def test_unconvertible_units_are_not_guessed(item: str) -> None:
    assert units.item_unit(item, units.table_unit("в теңге за килограмм")) is None


def test_item_key_is_exact_text_not_similarity() -> None:
    assert units.item_key("  Сахар-песок ") == units.item_key("сахар-песок") == "сахар-песок"
    assert units.item_key("Мёд") == units.item_key("Мед")
    assert units.item_key("Сахар песок") != units.item_key("Сахар-песок")


@pytest.mark.skipif(not all(p.exists() for p in KZ_FILES), reason="reference files not present")
def test_real_files_parse_without_errors() -> None:
    astana_sugar = []
    for path in KZ_FILES:
        table = kz_stat.parse_workbook(path.read_bytes())
        assert table.errors == []
        assert table.items == 57
        assert len(table.rows) >= 1190
        astana_sugar.append(
            next(r.price for r in table.rows if r.item == "Сахар-песок" and r.geography_id == "kz-astana")
        )
    # Checked by hand against the published sheets (row "Сахар-песок", column "Астана").
    assert astana_sugar == [Decimal(480), Decimal(471), Decimal(439)]
    parsed = parse_for_ingest(kz_stat.FILE_KIND, KZ_FILES[-1].read_bytes())
    assert parsed.meta["period"] == "2026-10-01" and parsed.errors == []
    assert kz_stat.FILE_KIND in FILE_KINDS


def test_unknown_file_kind_is_an_error() -> None:
    parsed = parse_for_ingest("intl_unknown", b"")
    assert [e.code for e in parsed.errors] == ["no_adapter"]
