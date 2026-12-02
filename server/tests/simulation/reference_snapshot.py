"""Test helper: a contract-shaped snapshot holding the committed real reference series (data/reference, see
SOURCES.md) in obs.*, plus an optional poisoned synthetic copy that calibration must ignore. Test-only loading: the
product reads snapshots built by the data session's builder."""

from __future__ import annotations

import csv
import secrets
from datetime import date
from pathlib import Path

import duckdb
from sqlalchemy import Engine

from xray.db.schema import ana
from xray.modules.sources.adapters.public import SIAT_PRODUCTS
from xray.warehouse.contract import create_contract_tables

REF = Path(__file__).resolve().parents[3] / "data" / "reference"
COLUMNS = (
    "dataset_id, data_class, source_id, observation_id, obs_date, obs_ts, freq, entity_id, owner_id, branch_id, "
    "product_id, product_key, spec_label, market_type, contract_type, auction_type, segment, region_id, district, "
    "price_type, price, price_value, currency, unit, price_unit_label, quantity, quantity_unit, promo, "
    "reliability_state, eligible, _file_id, _line"
)


def _price_rows(con: duckdb.DuckDBPyConnection, rows: list[tuple]) -> None:  # type: ignore[type-arg]
    con.executemany(f"INSERT INTO obs.price_observations ({COLUMNS}) VALUES ({', '.join('?' * 32)})", rows)


def load(con: duckdb.DuckDBPyConnection, *, poison: bool = False) -> None:
    create_contract_tables(con)
    rows = []
    with (REF / "siat-3780-2026-11-16.csv").open(encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        months = [(i, h) for i, h in enumerate(header) if "-M" in h]
        for line, rec in enumerate(reader, start=2):
            code, name = rec[0], rec[1]
            for i, h in months:
                value = float(rec[i]) if rec[i] else 0.0
                if value <= 0:
                    continue
                d = date(int(h[:4]), int(h[6:]), 1)
                rows.append(
                    (
                        "siat_3780",
                        "observed_public",
                        "siat.stat.uz",
                        f"{code}:{h}",
                        d,
                        None,
                        "month",
                        "UZ:market",
                        None,
                        None,
                        SIAT_PRODUCTS.get(code, code),
                        f"siat:{code}",
                        name,
                        "retail",
                        None,
                        None,
                        None,
                        "UZ",
                        None,
                        "average_market",
                        value,
                        value,
                        "UZS",
                        "kg",
                        "so‘m/kg",
                        None,
                        None,
                        None,
                        "accepted",
                        True,
                        "siat-3780-2026-11-16.csv",
                        line,
                    )
                )
                if poison:  # a synthetic copy with absurd growth: must never become a target
                    rows.append(
                        (
                            "synthetic_copy",
                            "synthetic_evaluation",
                            "test",
                            f"p:{code}:{h}",
                            d,
                            None,
                            "month",
                            "UZ:market",
                            None,
                            None,
                            code,
                            f"siat:{code}",
                            name,
                            "retail",
                            None,
                            None,
                            None,
                            "UZ",
                            None,
                            "average_market",
                            value * 2 ** (d.year - 2012),
                            value * 2 ** (d.year - 2012),
                            "UZS",
                            "unspecified",
                            "so‘m",
                            None,
                            None,
                            None,
                            "accepted",
                            True,
                            "poison.csv",
                            line,
                        )
                    )
    with (REF / "uzex-shakar-2024.csv").open(encoding="utf-8") as fh:
        for line, rec in enumerate(csv.DictReader(fh), start=2):
            kind = "range_min" if rec["narx_turi"] == "Minimum" else "range_max"
            value = float(rec["narx"])
            rows.append(
                (
                    "uzex_sugar_2024",
                    "observed_public",
                    "uzex.uz",
                    f"{line}",
                    date.fromisoformat(rec["sana"]),
                    None,
                    "day",
                    rec["sotuvchi"],
                    None,
                    None,
                    "sugar",
                    "uzex:shakar:ts2",
                    rec["nav_qadoq"],
                    "exchange",
                    None,
                    None,
                    None,
                    None,
                    None,
                    kind,
                    value,
                    value,
                    "UZS",
                    "t",
                    "so‘m/t",
                    None,
                    None,
                    None,
                    "accepted",
                    True,
                    "uzex-shakar-2024.csv",
                    line,
                )
            )
    with (REF / "tuman-kuzatuv.csv").open(encoding="utf-8") as fh:
        for line, rec in enumerate(csv.DictReader(fh), start=2):
            value = float(rec["qiymat"])
            rows.append(
                (
                    "narxtahlil_weekly",
                    "observed_public",
                    "narxtahlil.uz",
                    f"{line}",
                    date.fromisoformat(rec["sana"]),
                    None,
                    "week",
                    rec["tuman"],
                    None,
                    None,
                    rec["mahsulot"],
                    f"narx:{rec['mahsulot']}",
                    rec["mahsulot"],
                    "retail",
                    None,
                    None,
                    None,
                    "Toshkent",
                    rec["tuman"],
                    "district_average",
                    value,
                    value,
                    "UZS",
                    "unspecified",
                    "so‘m",
                    None,
                    None,
                    None,
                    "accepted",
                    True,
                    "tuman-kuzatuv.csv",
                    line,
                )
            )
    _price_rows(con, rows)
    with (REF / "usd-iyul-2024.csv").open(encoding="utf-8") as fh:
        for line, rec in enumerate(csv.DictReader(fh), start=2):
            con.execute(
                "INSERT INTO obs.factor_observations VALUES ('cbu_usd', 'observed_public', 'usd_uzs', ?, 'day', ?, "
                "'UZS/USD', ?, 'usd-iyul-2024.csv', ?)",
                [date.fromisoformat(rec["sana"]), float(rec["usd_uzs"]), rec["manba"], line],
            )


def register(engine: Engine, tmp_path: Path, *, poison: bool = False) -> str:
    path = tmp_path / "reference.duckdb"
    con = duckdb.connect(str(path))
    try:
        load(con, poison=poison)
    finally:
        con.close()
    snapshot_id = f"snp_test_reference_{secrets.token_hex(4)}"
    with engine.begin() as conn:
        conn.execute(
            ana.snapshots.insert().values(
                id=snapshot_id,
                status="ready",
                code_version="test",
                inputs={"reference": True},
                path=str(path),
            )
        )
    return snapshot_id
