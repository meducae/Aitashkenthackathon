"""`xray data report`: docs/data/INVENTORY.md and docs/data/QUALITY.md, generated from a snapshot's meta.* tables.

Every number in the two files is read from the snapshot (meta.datasets, meta.source_files, meta.quality_rules,
meta.quality_findings and the table row counts); nothing is typed by hand.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb

from xray.settings import REPO_ROOT
from xray.warehouse.contract import contract_tables

CLASS_LABELS = {
    "observed_public": "kuzatilgan, ochiq manba",
    "observed_authorized": "kuzatilgan, ruxsat bilan",
    "aggregated_observations": "agregatlangan kuzatuvlar",
    "synthetic_evaluation": "sintetik baholash",
    "simulation_output": "simulyatsiya natijasi",
}


def _fmt(n: Any) -> str:
    return f"{n:,}".replace(",", " ") if isinstance(n, int) else str(n)


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(_fmt(c) if c is not None else "—" for c in row) + " |" for row in rows]
    return out


def inventory(con: duckdb.DuckDBPyConnection) -> str:
    snap = con.execute(
        "SELECT snapshot_id, built_at, code_version, contract_version FROM meta.snapshot"
    ).fetchone()
    assert snap is not None
    lines = [
        "# Ma’lumotlar inventari",
        "",
        f"`xray data report` tomonidan {snap[0]} snapshotidan yaratilgan (qurilgan: {snap[1]:%Y-%m-%d %H:%M} UTC, kod "
        f"{snap[2]}, kontrakt {snap[3]}). Qo‘lda tahrirlamang.",
        "",
        "## Datasetlar",
        "",
    ]
    rows = con.execute(
        "SELECT dataset_id, label, provenance, observation_kind, coverage_start, coverage_end, rows, calendar_id, notes "
        "FROM meta.datasets ORDER BY dataset_id"
    ).fetchall()
    lines += _table(
        ["Dataset", "Nomi", "Ma’lumot sinfi", "Kuzatuv turi", "Boshlanish", "Tugash", "Qatorlar", "Kalendar"],
        [
            [f"`{r[0]}`", r[1], f"{r[2]} ({CLASS_LABELS.get(r[2], r[2])})", r[3], r[4], r[5], r[6], r[7]]
            for r in rows
        ],
    )
    lines += ["", "Izohlar:", ""]
    for r in rows:
        for note in json.loads(r[8]):
            lines.append(f"- `{r[0]}`: {note}")
    lines += ["", "## Fayllar", ""]
    files = con.execute(
        "SELECT dataset_id, name, rows, bytes, sha256, origin_ref FROM meta.source_files ORDER BY dataset_id, name"
    ).fetchall()
    lines += _table(
        ["Dataset", "Fayl", "Qatorlar", "Bayt", "sha256", "Manba"],
        [[f"`{f[0]}`", f[1], f[2], f[3], f"`{f[4][:16]}…`", f[5]] for f in files],
    )
    lines += ["", "## Jadvallar", ""]
    counts = []
    for table in contract_tables():
        n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # type: ignore[index]
        counts.append([f"`{table}`", n])
    lines += _table(["Jadval", "Qatorlar"], counts)
    lines += ["", "## Narx kuzatuvlari (obs.price_observations)", ""]
    obs = con.execute(
        "SELECT dataset_id, data_class, price_type, freq, any_value(price_unit_label), count(DISTINCT product_key), "
        "count(DISTINCT entity_id), count(*), min(obs_date), max(obs_date) FROM obs.price_observations "
        "GROUP BY dataset_id, data_class, price_type, freq ORDER BY 1, 3"
    ).fetchall()
    lines += _table(
        ["Dataset", "Sinf", "Narx turi", "Chastota", "Birlik", "Mahsulot kalitlari", "Subyektlar", "Qatorlar",
         "Boshlanish", "Tugash"],
        [[f"`{o[0]}`", o[1], o[2], o[3], o[4], o[5], o[6], o[7], o[8], o[9]] for o in obs],
    )  # fmt: skip
    lines += ["", "## Omillar (obs.factor_observations)", ""]
    factors = con.execute(
        "SELECT factor_id, dataset_id, data_class, unit, count(*), min(obs_date), max(obs_date) "
        "FROM obs.factor_observations GROUP BY ALL ORDER BY 1, 2"
    ).fetchall()
    lines += _table(
        ["Omil", "Dataset", "Sinf", "Birlik", "Qatorlar", "Boshlanish", "Tugash"],
        [[f"`{f[0]}`", f"`{f[1]}`", f[2], f[3], f[4], f[5], f[6]] for f in factors],
    )
    lines += ["", "## Savdo kalendarlari", ""]
    cal = con.execute(
        "SELECT calendar_id, basis, count(*), count(*) FILTER (WHERE is_trading_day), min(cal_date), max(cal_date) "
        "FROM obs.trading_calendar GROUP BY ALL ORDER BY 1"
    ).fetchall()
    lines += _table(
        ["Kalendar", "Asos", "Kunlar", "Savdo kunlari", "Boshlanish", "Tugash"], [list(c) for c in cal]
    )
    return "\n".join(lines) + "\n"


# The organizer's validated totals (its engine, `~/Desktop/UZEX(saralash)/uzex_engine`), used as the reference the
# snapshot must reproduce; the snapshot's own figures are computed below.
ORGANIZER_TARGETS = {
    "deals": "500 000",
    "annulled": "33 719",
    "usd": "6 590",
    "amount_all": "≈ 220,477 trln",
    "amount_realized": "≈ 205,739 trln",
    "class_a": "0",
    "U01_late_delivery": "17 805",
    "U02_same_broker_both_sides": "4 562",
    "U03_paid_delivery_overdue": "120",
}


def reconciliation(con: duckdb.DuckDBPyConnection) -> list[str]:
    row = con.execute(
        "SELECT count(*), count(*) FILTER (WHERE status = 'annulled'), count(*) FILTER (WHERE currency = 'USD'), "
        "sum(amount_uzs), sum(amount_uzs) FILTER (WHERE is_realized) FROM norm.deals "
        "WHERE dataset_id = 'uzex_registry_sample'"
    ).fetchone()
    assert row is not None
    violations = dict(
        con.execute(
            "SELECT rule_id, violations FROM meta.quality_rules WHERE dataset_id = 'uzex_registry_sample'"
        ).fetchall()
    )
    class_a = con.execute(
        "SELECT count(*), sum(violations) FROM meta.quality_rules WHERE dataset_id = 'uzex_registry_sample' "
        "AND classification = 'A'"
    ).fetchone()
    assert class_a is not None
    t = ORGANIZER_TARGETS
    rows = [
        ["Bitimlar", t["deals"], row[0]],
        ["Bekor qilingan (Аннулирован)", t["annulled"], row[1]],
        ["USD dagi bitimlar", t["usd"], row[2]],
        ["Summa, so‘m (hammasi)", t["amount_all"], f"{row[3]:,}".replace(",", " ")],
        ["Summa, so‘m (amalga oshgan)", t["amount_realized"], f"{row[4]:,}".replace(",", " ")],
        [f"A sinf qoidalari ({class_a[0]}) buzilishlari", t["class_a"], class_a[1]],
        *[[f"`{rule}`", t[rule], violations.get(rule)] for rule in ("U01_late_delivery",
          "U02_same_broker_both_sides", "U03_paid_delivery_overdue")],
    ]  # fmt: skip
    return [
        "### Moslashtirish (reconciliation)",
        "",
        "Tashkilotchi dvigateli tasdiqlagan jami ko‘rsatkichlar va shu snapshotdagi qiymatlar. USD bitimlar reyestrning "
        "o‘z (fiktiv) kursi bilan, kasr yarimidan juftga yaxlitlab so‘mga o‘girilgan.",
        "",
        *_table(["Ko‘rsatkich", "Tashkilotchi", "Snapshot"], rows),
        "",
    ]


def quality(con: duckdb.DuckDBPyConnection) -> str:
    snap = con.execute("SELECT snapshot_id FROM meta.snapshot").fetchone()
    assert snap is not None
    lines = [
        "# Ma’lumotlar sifati",
        "",
        f"`xray data report` tomonidan {snap[0]} snapshotidan yaratilgan. Qo‘lda tahrirlamang.",
        "",
        "Sinflar: A — tasdiqlangan xato (yozuv karantinga tushadi), C — qonuniy, lekin g‘ayrioddiy (yozuv qoladi, "
        "topilma qayd etiladi). Tahlilchi qarori (`src.record_decisions`) snapshot qurilishida qo‘llanadi.",
        "",
    ]
    for (dataset_id,) in con.execute(
        "SELECT DISTINCT dataset_id FROM meta.quality_rules ORDER BY 1"
    ).fetchall():
        lines += [f"## `{dataset_id}`", ""]
        rules = con.execute(
            "SELECT rule_id, title, classification, excludes, violations, note FROM meta.quality_rules "
            "WHERE dataset_id = ? ORDER BY classification, rule_id",
            [dataset_id],
        ).fetchall()
        lines += _table(
            ["Qoida", "Tavsif", "Sinf", "Chiqaradimi", "Buzilishlar", "Izoh"],
            [[f"`{r[0]}`", r[1], r[2], "ha" if r[3] else "yo‘q", r[4], r[5]] for r in rules],
        )
        if dataset_id == "uzex_registry_sample":
            lines += ["", *reconciliation(con)]
        states = con.execute(
            "SELECT reliability_state, count(*) FROM norm.deals WHERE dataset_id = ? GROUP BY 1 ORDER BY 1",
            [dataset_id],
        ).fetchall()
        if states:
            lines += ["", "Ishonchlilik holati (norm.deals):", ""]
            lines += _table(["Holat", "Bitimlar"], [list(s) for s in states])
        decisions = con.execute(
            "SELECT decision, count(*) FROM meta.quality_findings WHERE dataset_id = ? AND decision IS NOT NULL "
            "GROUP BY 1 ORDER BY 1",
            [dataset_id],
        ).fetchall()
        lines += [
            "",
            "Tahlilchi qarorlari: " + (", ".join(f"{d[0]} {d[1]}" for d in decisions) or "yo‘q"),
            "",
        ]
    missing = con.execute(
        "SELECT s.dataset_id, count(*) FILTER (WHERE o.is_missing), count(*) FROM ref.observations o "
        "JOIN ref.series s USING (series_id) GROUP BY 1 ORDER BY 1"
    ).fetchall()
    lines += ["## Manbadagi bo‘sh qiymatlar (ref.observations)", ""]
    lines += _table(["Dataset", "Bo‘sh (is_missing)", "Jami"], [list(m) for m in missing])
    unmapped = con.execute(
        "SELECT s.dataset_id, count(*) FROM ref.series s WHERE s.product_hint IS NULL GROUP BY 1 ORDER BY 1"
    ).fetchall()
    lines += [
        "",
        "Mahsulotga ishonchli bog‘lanmagan qatorlar faqat ref.* da qoladi, obs.* ga kirmaydi: "
        + (", ".join(f"`{u[0]}` {u[1]} seriya" for u in unmapped) or "yo‘q")
        + ".",
    ]
    return "\n".join(lines) + "\n"


def write_reports(out_dir: Path | None = None, path: str | None = None) -> list[Path]:
    from xray.warehouse.access import current_snapshot

    if path is None:
        _, path = current_snapshot()
    if path is None:
        raise SystemExit("no current snapshot: run `xray snapshot build --wait` first")
    out_dir = out_dir or REPO_ROOT / "docs" / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(path, read_only=True)
    try:
        written = []
        for name, text in (("INVENTORY.md", inventory(con)), ("QUALITY.md", quality(con))):
            target = out_dir / name
            target.write_text(text, encoding="utf-8")
            written.append(target)
        return written
    finally:
        con.close()
