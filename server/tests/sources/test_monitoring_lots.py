"""uzex.uz monitoring prices are lot prices (P0 of 2026-12-03, Workflow B on snp_20261202T211902_36c47d).

Monitoring rows of different contracts of one seller were merged into one series as unit `t`. The cited series:
- Максам Чирчик, urea, range_min: 4 500 000 and 450 009 000 on 2026-11-27, 4 500 000 and 460 182 000 on 11-30,
  460 181 700 and 4 501 090 on 12-02;
- HUAXIN CEMENT JIZZAKH, cement, range_min: 28 055 789 and 630 899 on 2026-12-01.

The page rows below are copied from the pages stored by the 2026-12-03 collection: monitoring_{57080, 409213, 97172,
413682, 54749}_2026-12-03.html. The register's deal values show the page price is the price of one lot: contract
57080 (lot 1 t) 4 501 090 per t; 413682, deals of 55 t, 28 053 000 per lot; 409213 and 97172 (kg), 450 009 per
100 kg. Only the ContractsSumNew listing states a lot (57080 and 54749: "1"). The register states the unit only.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import duckdb
import pytest

from xray.modules.sources import ingest
from xray.modules.sources.adapters.common import UNKNOWN_UNIT, ContractRecord, Parsed
from xray.modules.sources.adapters.uzex import ContractInfo, parse_lot, parse_monitoring_html
from xray.modules.sources.fetch import _plan_listing
from xray.warehouse.build import observed
from xray.warehouse.build.snapshot import _load_dimensions
from xray.warehouse.contract import create_contract_tables

UREA = 'Карбамид марки «Б», в мешках, АО "Максам Чирчик"'
PAGES: dict[str, tuple[str, list[tuple[str, str, str]]]] = {
    "57080": (UREA, [
        ("2026.12.02", "4501090.00 сум", "4503777.00 сум"),
        ("2026.12.01", "4500000.00 сум", "4500000.00 сум"),
        ("2026.11.30", "4500000.00 сум", "4500001.00 сум"),
        ("2026.11.27", "4500000.00 сум", "4500000.00 сум"),
        ("2026.11.26", "4500099.00 сум", "4500099.00 сум"),
    ]),
    "97172": (UREA, [("2026.12.02", "460181.70 сум", "460181.70 сум"), ("2026.11.30", "460182.00 сум", "460182.00 сум")]),
    "409213": (UREA, [("2026.11.27", "450009.00 сум", "450009.00 сум"), ("2026.11.18", "450009.00 сум", "450009.00 сум")]),
    "413682": ('Портландцемент Цем II А-И 32,5 Н ООО ИП "HUAXIN CEMENT JIZZAKH"', [
        ("2026.12.02", "28053000.00 сум", "28053000.00 сум"),
        ("2026.12.01", "28055789.00 сум", "28055789.00 сум"),
    ]),
    "54749": ('Портландцемент ЦЕМ II A-И 32,5 Н - ООО ИП "HUAXIN CEMENT JIZZAKH"', [
        ("2026.12.01", "630899.00 сум", "630899.00 сум"),
    ]),
}  # fmt: skip
LISTING = "uzex.uz shartnomalar ro‘yxati (ContractsSumNew), 2026-12-03"
REGISTER = "uzex.uz bitimlar reyestri (Trade/List), 2026-12-03"
# What the 2026-12-03 collection knew: listing lots for 57080 and 54749, the register's unit for the other three.
AS_COLLECTED = {
    "57080": ContractInfo("57080", UREA, "тонна", LISTING, Decimal(1)),
    "54749": ContractInfo("54749", PAGES["54749"][0], "тонна", LISTING, Decimal(1)),
    "409213": ContractInfo("409213", "Карбамид «Б» (в мешках)", "килограмм", REGISTER),
    "97172": ContractInfo("97172", "Карбамид «Б» (в мешках)", "килограмм", REGISTER),
    "413682": ContractInfo("413682", "Портландцемент II/А-И 32,5 Н (навал)", "тонна", REGISTER),
}


def _page(name: str, rows: list[tuple[str, str, str]]) -> bytes:
    body = "".join(f"<tr><td>{d}</td><td>{lo}</td><td>{hi}</td></tr>" for d, lo, hi in rows)
    return (
        "<html><body><table><tr><th>Savdoga qo'yish sanasi</th><th>Minimal narx</th><th>Maksimal narx</th></tr>"
        f"<tr><td>Davr: 05.11.2026 - 04.12.2026 Shartnoma nomi: {name}</td></tr>{body}</table></body></html>"
    ).encode()


def _parsed(contracts: dict[str, ContractInfo]) -> list[observed.SourceFile]:
    out = []
    for cid, (name, rows) in PAGES.items():
        url = f"https://uzex.uz/home/monitoring?contractid={cid}"
        parsed = parse_monitoring_html(_page(name, rows), cid, url, contracts)
        out.append(observed.SourceFile(f"file-{cid}", f"monitoring_{cid}_2026-12-03.html", parsed))
    return out


def _snapshot(contracts: dict[str, ContractInfo]) -> tuple[duckdb.DuckDBPyConnection, dict[str, int]]:
    con = duckdb.connect(":memory:")
    create_contract_tables(con)
    _load_dimensions(con)
    d = observed.dataset_for("uzex_monitoring")
    stats = observed.write_prices(
        con, d, observed._newest_wins(_parsed(contracts)), write_ref=True, flag_conflicts=True
    )
    return con, stats


def _series(con: duckdb.DuckDBPyConnection, day: str, product: str) -> list[tuple[Any, ...]]:
    return con.execute(
        "SELECT split_part(observation_id, ':', 1), product_key, unit, price, eligible, reliability_state "
        "FROM obs.price_observations WHERE obs_date = ? AND price_type = 'range_min' AND product_id = ? ORDER BY 1",
        [date.fromisoformat(day), product],
    ).fetchall()


def test_lot_prices_become_unit_prices_only_where_the_lot_is_stated() -> None:
    files = {f.file_id.removeprefix("file-"): f.parsed for f in _parsed(AS_COLLECTED)}
    stated = files["57080"].prices[0]
    assert (stated.unit, stated.price, stated.spec_label) == (
        "t",
        Decimal("4501090.00"),
        "Карбамид марки «Б», в мешках",
    )
    cement = files["54749"].prices[0]
    assert (cement.unit, cement.price) == ("t", Decimal("630899.00"))
    for cid, published in (("409213", "450009.00"), ("97172", "460181.70"), ("413682", "28053000.00")):
        record = files[cid].prices[0]
        assert record.unit == UNKNOWN_UNIT, cid  # the lot is not stated: no unit is assumed
        assert record.price == Decimal(published), cid  # the published lot price, unchanged
        assert record.spec_label.endswith(f"· shartnoma {cid}"), cid  # a key of its own contract
        assert "Bir lot narxi" in record.notes["price_basis"]


def test_the_cited_series_no_longer_merge_contracts() -> None:
    con, stats = _snapshot(AS_COLLECTED)
    try:
        # urea, 2026-11-27, 11-30 and 12-02: the per-t series holds contract 57080 alone; 409213 and 97172 have keys of
        # their own, so the ×100 levels never meet in one series.
        for day, per_t_price, other, lot_price in (
            ("2026-11-27", "4500000", "409213", "450009"),
            ("2026-11-30", "4500000", "97172", "460182"),
            ("2026-12-02", "4501090", "97172", "460181.7"),
        ):
            rows = _series(con, day, "urea")
            per_t = [r for r in rows if r[2] == "t"]
            assert [(r[0], r[3]) for r in per_t] == [("57080", Decimal(per_t_price))]
            own = next(r for r in rows if r[0] == other)
            assert own[2] == UNKNOWN_UNIT and own[3] == Decimal(lot_price) and own[1] != per_t[0][1]
        # cement, 2026-12-01: 54749 per t, 413682 a lot price under its own key
        rows = _series(con, "2026-12-01", "cement")
        assert [(r[0], r[2], r[3]) for r in rows] == [
            ("413682", UNKNOWN_UNIT, Decimal("28055789.0000")),
            ("54749", "t", Decimal("630899.0000")),
        ]
        assert rows[0][1] != rows[1][1]
        key_notes = con.execute(
            "SELECT comparability_notes FROM norm.product_keys WHERE product_key = ?", [rows[0][1]]
        ).fetchone()
        assert key_notes and "Bir lot narxi" in key_notes[0]  # the screen says why the key stands alone
        assert stats["conflicting_price"] == 0
        assert observed.mixed_contract_jumps(con) == []
        # every series of the dataset comes from one contract, or from contracts that state unit and lot
        mixed = con.execute(
            "SELECT entity_id, product_key, price_type FROM obs.price_observations WHERE unit = ? "
            "GROUP BY ALL HAVING count(DISTINCT split_part(observation_id, ':', 1)) > 1",
            [UNKNOWN_UNIT],
        ).fetchall()
        assert mixed == []
    finally:
        con.close()


def test_stated_lots_join_contracts_and_each_contract_of_one_seller_is_its_own_series() -> None:
    # The listing states "100" килограмм for 3 118 contracts; with that lot the two kg contracts are per-t prices
    # beside 57080. One seller's contracts under one specification each keep their own per-t series (never one day's
    # average of two contracts); only one contract with two prices on one day would be conflicting_price.
    contracts = {
        **AS_COLLECTED,
        "409213": ContractInfo("409213", UREA, "килограмм", LISTING, Decimal(100)),
        "97172": ContractInfo("97172", UREA, "килограмм", LISTING, Decimal(100)),
    }
    con, stats = _snapshot(contracts)
    try:
        rows = _series(con, "2026-11-27", "urea")
        assert [(r[0], r[2], r[3], r[4], r[5]) for r in rows] == [
            ("409213", "t", Decimal("4500090.0000"), True, "accepted"),
            ("57080", "t", Decimal("4500000.0000"), True, "accepted"),
        ]
        assert rows[0][1] != rows[1][1]  # one series per contract
        assert _series(con, "2026-11-18", "urea") == [
            ("409213", rows[0][1], "t", Decimal("4500090.0000"), True, "accepted")
        ]
        # 97172 (also stated per 100 kg) is the seller's third per-t contract under the same specification
        assert (stats["conflicting_price"], stats["per_contract_series"]) == (0, 3)
        suffixes = {
            r[0].rsplit(" · ", 1)[-1]
            for r in con.execute(
                "SELECT label_uz FROM norm.product_keys WHERE product_id = 'urea' AND label_uz LIKE '%shartnoma%'"
            ).fetchall()
        }
        assert suffixes == {"shartnoma 409213", "shartnoma 57080", "shartnoma 97172"}
        labels = dict(
            con.execute(
                "SELECT product_key, label_uz FROM norm.product_keys WHERE product_key IN (?, ?)",
                [rows[0][1], rows[1][1]],
            ).fetchall()
        )
        assert labels[rows[0][1]].endswith("shartnoma 409213") and labels[rows[1][1]].endswith(
            "shartnoma 57080"
        )
        notes = json.loads(
            con.execute(
                "SELECT comparability_notes FROM norm.product_keys WHERE product_key = ?", [rows[0][1]]
            ).fetchone()[0]  # type: ignore[index]
        )
        assert any(n.startswith(observed.PER_CONTRACT_NOTE) for n in notes)
        assert observed.mixed_contract_jumps(con) == []  # 4 500 090 against 4 500 099: the same level
    finally:
        con.close()


def test_the_check_finds_contracts_of_different_lots_in_one_series() -> None:
    # A wrong stated lot (1 kg where the page prices 100 kg) puts 409213 at 450 009 000 per t beside 57080 at
    # 4 500 099: the two contracts are separate series, and the check across the seller's per-t series names the
    # ×100 steps between them, from 11-18 to 11-26 first.
    contracts = {**AS_COLLECTED, "409213": ContractInfo("409213", UREA, "килограмм", LISTING, Decimal(1))}
    con, _ = _snapshot(contracts)
    try:
        jumps = observed.mixed_contract_jumps(con)
        assert jumps and {frozenset((j[5], j[6])) for j in jumps} == {frozenset(("409213", "57080"))}
        assert {(j[2], j[3], j[4], j[5], j[6]) for j in jumps} >= {
            ("range_min", date(2026, 11, 18), date(2026, 11, 26), "409213", "57080"),
            ("range_max", date(2026, 11, 18), date(2026, 11, 26), "409213", "57080"),
        }
    finally:
        con.close()


def _contract_file(kind: str, day: str, unit: str, lot: str) -> tuple[ingest.FileRow, Parsed]:
    row = ingest.FileRow(
        id=uuid4(), source_id="uzex_contracts", sha256="0" * 64, bytes=1, original_name=f"{kind}_{day}.html",
        storage_key="x", origin="fetch", origin_ref=None, file_kind=kind, data_class=None,
        received_at=datetime.fromisoformat(f"{day}T05:00:00+00:00"), status="ingested", columns=None, row_count=1,
    )  # fmt: skip
    parsed = Parsed(columns=[], encoding="utf-8", rows=1)
    parsed.contracts = [
        ContractRecord(1, "409213", "Карбамид «Б» (в мешках)", "", lot, unit, None, "", "urea")
    ]
    return row, parsed


@pytest.mark.parametrize(("register_unit", "lot"), [("килограмм", Decimal(100)), ("тонна", None)])
def test_a_newer_register_row_keeps_the_listing_lot_only_for_the_same_unit(
    monkeypatch: Any, register_unit: str, lot: Decimal | None
) -> None:
    files = [
        _contract_file("contracts_html", "2026-12-02", "килограмм", "100"),
        _contract_file("deals_html", "2026-12-03", register_unit, ""),
    ]
    by_id = {str(row.id): parsed for row, parsed in files}
    monkeypatch.setattr(ingest, "read_bytes", lambda row, store, settings=None: b"")
    monkeypatch.setattr(ingest, "parse_stored", lambda row, data, **_: by_id[str(row.id)])
    info, _ = ingest.contract_context([row for row, _ in files], store=None)  # type: ignore[arg-type]
    assert info["409213"].unit_raw == register_unit and info["409213"].lot == lot


def test_lot_cells_and_the_listing_page_cap() -> None:
    assert [parse_lot(v) for v in ("1", "100", "0,5", "", "0", "лот", None)] == [
        Decimal(1),
        Decimal(100),
        Decimal("0.5"),
        None,
        None,
        None,
        None,
    ]
    today = date(2026, 12, 3)
    # the old key stopped at page 30 of a listing that goes on; the new key wins where both are stored
    assert len(list(_plan_listing({}, {"max_pages": 30, "listing_max_pages": 80}, today, 1000))) == 80
    assert len(list(_plan_listing({}, {"max_pages": 30}, today, 1000))) == 30
