"""`xray verify` end to end: fixture raw pages go through the real ingestion and snapshot build, then every number the
landing shows is recomputed from the stored raw files and must match what the page prints.

Fixture pages: four uzex.uz WeeklyQuotes import weeks (domestic) ending two weeks ago, one CBU USD/UZS day, and the
committed cbu.uz base-rate workbook through the regulatory loader. Dates are relative to today, so the numbers are
current whenever the test runs."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from xray.core.errors import UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.core.timeutil import tashkent_today
from xray.db.schema import ana, reg, src
from xray.modules.public import cli as public_cli
from xray.modules.public import numbers, service
from xray.modules.public import router as public_router
from xray.modules.public.numbers import Number, Row
from xray.modules.public.verify import DataReparse, RawValue, StoredFiles, verify
from xray.modules.regulatory import service as regulatory
from xray.modules.regulatory.cli import reference_dir
from xray.modules.regulatory.reference import read_reference
from xray.modules.sources import ingest
from xray.settings import get_settings
from xray.warehouse.access import context_for, invalidate_cache
from xray.warehouse.build import build_snapshot

TODAY = tashkent_today()
LATEST = TODAY - timedelta(days=TODAY.weekday() + 14)  # the Monday two weeks back: current, not stale
WEEKS = [LATEST - timedelta(weeks=3 - i) for i in range(4)]  # the four open import weeks
SUGAR = "Shakar (TS-2 toifali)"
FLOUR = "Bug‘doy uni 1 nav"
SOURCES = ("uzex_weekly_quotes", "cbu_rates")


def _fmt(value: int) -> str:
    return f"{value:,}".replace(",", " ") + ",00"


def _row(n: int, name: str, price: int, change: int, quote_week: date) -> str:
    pct = f"{Decimal(100 * change) / (price - change):.2f}".replace(".", ",") if change else "0,00"
    cells = [str(n), name, _fmt(price), _fmt(change) if change else "0,00", f"{pct}%",
             f"{quote_week:%d.%m.%Y}", f"{quote_week + timedelta(days=4):%d.%m.%Y}"]  # fmt: skip
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def _page(import_id: int, week: date, rows: list[str]) -> bytes:
    header = "".join(
        f"<th>{h}</th>"
        for h in ("№", "Tovar nomi", "Joriy narx", "Narx o'zgarishi", "O'zgarish, %", "Boshlanish sanasi",
                  "Tugash sanasi")
    )  # fmt: skip
    period = f"{week:%d.%m.%Y} - {week + timedelta(days=4):%d.%m.%Y} (Внутренние)"
    return (
        '<html><body><form><select id="ImportId" name="ImportId">'
        f'<option value="{import_id}" selected="selected">{period}</option></select></form>'
        f"<table><tr>{header}</tr>{''.join(rows)}</table></body></html>"
    ).encode()


def _weekly_pages() -> list[tuple[int, str, bytes]]:
    """Sugar: 11 895 000 in force at the window start, +25 000 in week 2, flat after; the page states its change.
    Flour: a quote from before the window, carried until the latest week's −41 000."""
    flour_start = WEEKS[0] - timedelta(weeks=2)
    pages = [
        [_row(1, SUGAR, 11_895_000, 0, WEEKS[0]), _row(2, FLOUR, 4_100_000, 0, flour_start)],
        [_row(1, SUGAR, 11_920_000, 25_000, WEEKS[1]), _row(2, FLOUR, 4_100_000, 0, flour_start)],
        [_row(1, SUGAR, 11_920_000, 0, WEEKS[2])],
        [_row(1, FLOUR, 4_059_000, -41_000, WEEKS[3]), _row(2, SUGAR, 11_920_000, 0, WEEKS[3])],
    ]
    return [
        (
            900 + i,
            f"https://uzex.uz/WeeklyQuotes?importId={900 + i}&page=1&length=100",
            _page(900 + i, WEEKS[i], rows),
        )
        for i, rows in enumerate(pages)
    ]


@pytest.fixture(scope="module")
def built(engine: Any) -> Iterator[Any]:
    settings = get_settings().model_copy(update={"registry_dir": None})
    store = LocalObjectStore(settings.objects_dir)
    pages, rates = regulatory.pages_from_reference(read_reference(reference_dir()))
    with engine.connect() as conn:
        had_rates = conn.execute(select(reg.reference_rates.c.id).limit(1)).first() is not None
        previous = conn.execute(select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)).scalar()
    files = []
    with engine.begin() as conn:
        regulatory.load(conn, store, pages, rates)
        ingest.seed_sources(conn)
        for import_id, url, html in _weekly_pages():
            row, _ = ingest.register_file(
                conn, store, "uzex_weekly_quotes", data=html, original_name=f"weekly_quotes_{import_id}_1.html",
                origin="fetch", origin_ref=url, file_kind="weekly_quotes_html",
            )  # fmt: skip
            files.append(row.id)
            ingest.ingest_file(conn, store, row.id)
        day = TODAY - timedelta(days=1)
        cbu = [{"Ccy": "USD", "Code": "840", "Nominal": "1", "Rate": "12045.67", "Date": f"{day:%d.%m.%Y}"}]
        row, _ = ingest.register_file(
            conn, store, "cbu_rates", data=json.dumps(cbu).encode(), original_name=f"cbu_usd_{day}.json",
            origin="fetch", origin_ref=f"https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/{day}/", file_kind="cbu_json",
        )  # fmt: skip
        files.append(row.id)
        ingest.ingest_file(conn, store, row.id)
    result = build_snapshot(engine, promote=False, settings=settings)
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        conn.execute(
            insert(ana.snapshots)
            .values(id=result.snapshot_id, status="ready", code_version="test", inputs={}, path=result.path,
                    is_current=True)
            .on_conflict_do_update(index_elements=[ana.snapshots.c.id], set_={"is_current": True})
        )  # fmt: skip
    invalidate_cache()
    public_router.cache.clear()
    yield result, store, settings
    # The fixture files would otherwise enter later snapshots of this test database.
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        if previous:
            conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True))
        conn.execute(delete(src.ingestion_errors).where(src.ingestion_errors.c.source_file_id.in_(files)))
        conn.execute(delete(src.source_files).where(src.source_files.c.id.in_(files)))
        if not had_rates:
            conn.execute(delete(reg.reference_rates))
    invalidate_cache()
    public_router.cache.clear()


def test_every_landing_number_is_confirmed_from_the_raw_files(built: Any, engine: Any) -> None:
    result, store, settings = built
    ctx = context_for(None)
    try:
        con = ctx.duck()
        with engine.connect() as conn:
            shown = service.highlights(conn, con, ctx.snapshot_id)
            ids = [i.number_id for i in shown.items if i.number_id]
            # Sugar is the headline (+0,21% over 4 weeks), flour the ticker; the base rate and USD/UZS are current.
            assert ids[0] == shown.items[0].number_id and shown.items[0].kind == "headline"
            assert shown.items[0].shown == "+0,21%" and not shown.items[0].stale
            assert {i.kind for i in shown.items} >= {"headline", "exchange_quote", "cbu_base_rate", "usd_uzs"}
            # The data session's re-parse service (the CLI's reader) and the direct stored-file reader must agree.
            readers = {
                "reparse": DataReparse(conn, con, store, settings),
                "files": StoredFiles(conn, store, settings),
            }
            all_reports: dict[str, dict[str, Any]] = {name: {} for name in readers}
            for name, reader in readers.items():
                for number_id in ids:
                    number = numbers.find(con, number_id)
                    assert number is not None, number_id
                    all_reports[name][number_id] = verify(number, reader)
    finally:
        ctx.close()
    for reports in all_reports.values():
        for number_id, report in reports.items():
            assert report.ok, "\n".join(report.lines())
            assert report.recomputed == next(i.shown for i in shown.items if i.number_id == number_id)
    reports = all_reports["reparse"]
    by_kind = {i.kind: reports[i.number_id] for i in shown.items if i.number_id}
    # The source's own published change was checked against ours (sugar +25 000 / 0,21%; flour −41 000 / −1,00%).
    assert any("manba o‘zgarishi" in c.text for c in by_kind["headline"].checks)
    assert any("manba o‘zgarishi" in c.text and "-41000" in c.text for c in by_kind["exchange_quote"].checks)
    assert by_kind["exchange_quote"].shown == "−1,00%"
    assert by_kind["usd_uzs"].shown == "12 045,67 so‘m"


def test_the_cli_confirms_all_and_rejects_an_unknown_id(built: Any, capsys: Any) -> None:
    import argparse

    parser = argparse.ArgumentParser()
    public_cli.register(parser.add_subparsers())
    args = parser.parse_args(["verify", "--all"])
    assert args.fn(args) == 0
    out = capsys.readouterr().out
    assert "TASDIQLANMADI" not in out and out.count("NATIJA: TASDIQLANDI") >= 4
    args = parser.parse_args(["verify", "uzex.wq4w.nothing~00000000"])
    assert args.fn(args) == 2


class _Altered:
    """A reader whose raw value differs from the snapshot's: verify must refuse the number."""

    def read(self, row: Row, number: Number) -> RawValue:
        return RawValue(row.value + 1, row.line, "0" * 64)


def test_a_raw_value_that_differs_fails_verification(built: Any) -> None:
    ctx = context_for(None)
    try:
        number = next(n for n in numbers.weekly_changes(ctx.duck()) if n.product_id == "sugar")
    finally:
        ctx.close()
    report = verify(number, _Altered())
    assert not report.ok
    assert any(not c.ok and "faylda" in c.text for c in report.checks)


class _Published:
    """The real uzex.uz shape: prices and changes printed rounded, the percentage printed without a sign."""

    def __init__(self, notes: dict[Row, dict[str, str]]) -> None:
        self.notes = notes

    def read(self, row: Row, number: Number) -> RawValue:
        return RawValue(row.value, row.line, "0" * 64, self.notes.get(row, {}), row.value)


def _flour(prices: list[str]) -> Number:
    weeks = [date(2026, 10, 26) + timedelta(weeks=i) for i in range(len(prices))]
    roles = ["start", *["context"] * (len(prices) - 2), "end"]
    rows = [Row(role, f"q{i}", d, FLOUR, Decimal(p), "", "f", i + 1)
            for i, (role, d, p) in enumerate(zip(roles, weeks, prices, strict=True))]  # fmt: skip
    value = numbers.change_pct(rows[0].value, rows[-1].value)
    return Number(
        number_id="uzex.wq4w.flour~test", kind="change", title_uz=FLOUR, method_id="m", formula="f",
        dataset_id=numbers.WEEKLY_DATASET, source_id="uzex_weekly_quotes", data_class=numbers.OBSERVED[0],
        value=value, precision=2, unit="%", as_of=weeks[-1], window_start=weeks[0], window_end=weeks[-1],
        rows=rows, limitations=[], product_id="flour", product_key="flour~test", label=FLOUR,
    )  # fmt: skip


def test_the_published_change_allows_the_sources_own_rounding_and_unsigned_percent() -> None:
    """From snp_20261202T122955_35ed57 (flour, 1-nav): the page prints −103 682,16 next to 2,51% (no sign), and
    22 791,73 where the printed prices differ by 22 791,72 (the source subtracts unrounded prices)."""
    number = _flour(["4125876.50", "4022194.34", "3997080.30", "4019872.02"])
    r = number.rows
    notes = {
        r[1]: {"change": "-103 682,16", "change_pct": "2,51%"},
        r[2]: {"change": "-25 114,04", "change_pct": "0,62%"},
        r[3]: {"change": "22 791,73", "change_pct": "0,57%"},
    }
    report = verify(number, _Published(notes))
    assert report.ok, "\n".join(report.lines())
    assert sum("manba o‘zgarishi" in c.text for c in report.checks) == 3
    # A change off by more than the last printed digit, or a signed percentage of the wrong sign, still fails.
    for bad in (
        {"change": "22 791,75", "change_pct": "0,57%"},
        {"change": "22 791,73", "change_pct": "-0,57%"},
    ):
        report = verify(number, _Published({**notes, r[3]: bad}))
        assert not report.ok and any(not c.ok and "manba o‘zgarishi" in c.text for c in report.checks)


class _Missing:
    """A reader whose stored file is gone from its objects directory (e.g. run from a worktree with its own var)."""

    objects_dir = "/work/tree/var/objects"

    def read(self, row: Row, number: Number) -> RawValue:
        raise UnprocessableData("Fayl topilmadi: haftalik.html", code="object_missing")


def test_a_missing_stored_file_names_the_objects_directory() -> None:
    report = verify(_flour(["100", "101"]), _Missing())
    assert not report.ok
    failed = [c.text for c in report.checks if not c.ok]
    assert failed and all("obyektlar katalogi: /work/tree/var/objects" in t for t in failed)
    assert all("Fayl topilmadi" in t for t in failed)


def test_other_read_errors_do_not_name_the_directory() -> None:
    class _Other(_Missing):
        def read(self, row: Row, number: Number) -> RawValue:
            raise UnprocessableData("sha256 mos emas", code="sha256_mismatch")

    report = verify(_flour(["100", "101"]), _Other())
    assert all("obyektlar katalogi" not in c.text for c in report.checks)


def test_the_real_reader_reports_its_objects_directory(tmp_path: Any) -> None:
    reader = DataReparse(None, None, LocalObjectStore(tmp_path / "objects"))  # type: ignore[arg-type]
    assert reader.objects_dir == tmp_path / "objects"
