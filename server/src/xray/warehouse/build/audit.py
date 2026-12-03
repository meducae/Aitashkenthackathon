"""Directive 11 §20: the audit of extreme displayed percentage changes (docs/data/QUALITY_AUDIT.md).

Two parts:
- `findings(con, dataset_id)`: the build's feed into the review queue (quality.py, decision 69). Only rules that
  name a checkable defect; a reviewer then marks each item an artefact or a valid extreme. Nothing else is hidden.
- `report(con, snapshot_id)`: the §20 checklist over a built snapshot and every displayed change of at least
  EXTREME_PCT percent (GET /observations/market-watch), each classified by deterministic checks. Run it as
      uv run python -m xray.warehouse.build.audit SNAPSHOT.duckdb OUT.json
  A higher price is never evidence of misconduct, and an invalid observation is never misconduct either: the audit
  speaks about data, not about sellers.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from xray.warehouse.build.quality import Rule

EXTREME_PCT = 50.0
LOCAL_RATIO = 2.0  # a unit's step, and its step against the other units' median step
POWER_TOLERANCE = 0.03
# The product's own text naming a foreign currency (uzex.uz weekly quotes: "(AQSh dollar)", "(dollar AQSH)"). "EVRO"
# in a fuel name is the Euro emission standard, not a currency, and is not matched.
STATED_CURRENCY = re.compile(r"AQSh\s+dollar|dollar\s+AQSh|\bUSD\b|доллар|долл\.", re.IGNORECASE)

STATED_CURRENCY_RULE = Rule(
    "audit20.stated_currency",
    "Narx xorijiy valyutada e’lon qilingan (manba matnida): so‘mdagi qatorga qo‘shilmaydi",
    "A",
    excludes=True,
    note="§20 valyuta miqyosi: manba mahsulot nomida AQSh dollarini ko‘rsatadi, qator esa so‘mda.",
)
POWER_OF_TEN_RULE = Rule(
    "audit20.power_of_ten",
    "Ketma-ket ikki kuzatuv 10, 100 yoki 1000 barobar farq qiladi (birlik yoki kasr xatosi ehtimoli)",
    "B",
    excludes=False,
    note="§20 kilogramm va tonna, valyuta miqyosi: ko‘rib chiquvchi qaror qiladi; qaror bo‘lmaguncha yashirilmaydi.",
)
LOCAL_EXTREME_RULE = Rule(
    "audit20.local_extreme",
    "Bitta hudud yoki tumanda kamida 2 barobar o‘zgarish, qolganlari bunday o‘zgarmagan",
    "B",
    excludes=False,
    note="§20 noto‘g‘ri guruhlash yoki yozuv xatosi ehtimoli; haqiqiy mahalliy keskin o‘zgarish ham bo‘lishi mumkin.",
)
RULES = (STATED_CURRENCY_RULE, POWER_OF_TEN_RULE, LOCAL_EXTREME_RULE)
AGGREGATE_TYPES = ("region_aggregate", "district_aggregate")


# ------------------------------------------------------------------------------------------------------ the feed
def findings(con: duckdb.DuckDBPyConnection, dataset_id: str) -> list[tuple[str, str, str | None]]:
    out: list[tuple[str, str, str | None]] = []
    currency: set[str] = set()
    for oid, label, price in con.execute(
        "SELECT observation_id, spec_label, price FROM obs.price_observations WHERE dataset_id = ? AND eligible "
        "ORDER BY observation_id",
        [dataset_id],
    ).fetchall():
        if label and STATED_CURRENCY.search(label):
            currency.add(oid)
            out.append((STATED_CURRENCY_RULE.rule_id, oid, f"«{label}»: {price:f} so‘m qatorida"))
    for oid, prev_day, day, prev_p, p in _steps(con, dataset_id):
        if oid in currency:
            continue
        ratio = max(p / prev_p, prev_p / p)
        power = next((k for k in (10, 100, 1000) if abs(ratio / k - 1) <= POWER_TOLERANCE), None)
        if power:
            out.append(
                (
                    POWER_OF_TEN_RULE.rule_id,
                    oid,
                    f"×{ratio:.2f} (≈{power}): {prev_p:g} → {p:g} ({prev_day} → {day})",
                )
            )
    out.extend(_local_extremes(con, dataset_id))
    return out


def _steps(con: duckdb.DuckDBPyConnection, dataset_id: str) -> list[tuple[str, date, date, float, float]]:
    """Consecutive eligible observations of one series (entity, product key, price type) with positive prices."""
    return [
        (r[0], r[1], r[2], float(r[3]), float(r[4]))
        for r in con.execute(
            """WITH s AS (
                   SELECT observation_id, obs_date, price_value AS p,
                          lag(price_value) OVER w AS prev_p, lag(obs_date) OVER w AS prev_d
                   FROM obs.price_observations
                   WHERE dataset_id = ? AND eligible AND price_value > 0
                   WINDOW w AS (PARTITION BY entity_id, product_key, price_type ORDER BY obs_date, observation_id))
               SELECT observation_id, prev_d, obs_date, prev_p, p FROM s WHERE prev_p IS NOT NULL
               ORDER BY observation_id""",
            [dataset_id],
        ).fetchall()
    ]


def _local_extremes(con: duckdb.DuckDBPyConnection, dataset_id: str) -> list[tuple[str, str, str | None]]:
    """Regional statistics (region and district averages): a unit whose step between two consecutive periods of the
    series is at least LOCAL_RATIO times, and LOCAL_RATIO times the median step of the other units that publish both
    periods (at least 3 of them)."""
    rows = con.execute(
        """SELECT o.product_key, o.price_type, o.entity_id, o.obs_date, o.price_value, o.observation_id
           FROM obs.price_observations o
           JOIN obs.entities e ON e.dataset_id = o.dataset_id AND e.entity_id = o.entity_id
           WHERE o.dataset_id = ? AND o.eligible AND o.price_value > 0 AND e.entity_type IN ('region_aggregate',
                 'district_aggregate')
           ORDER BY 1, 2, 4, 3""",
        [dataset_id],
    ).fetchall()
    series: dict[tuple[str, str], dict[date, dict[str, tuple[float, str]]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for key, ptype, entity, day, p, oid in rows:
        series[(key, ptype)][day][entity] = (p, oid)
    out: list[tuple[str, str, str | None]] = []
    for by_day in series.values():
        days = sorted(by_day)
        for before, now in zip(days, days[1:], strict=False):
            both = {e: (by_day[before][e][0], v) for e, v in by_day[now].items() if e in by_day[before]}
            if len(both) < 4:
                continue
            steps = {e: v[0] / b for e, (b, v) in both.items()}
            for entity, step in steps.items():
                others = statistics.median(s for e, s in steps.items() if e != entity)
                own = max(step, 1 / step)
                against = max(step / others, others / step)
                if own >= LOCAL_RATIO and against >= LOCAL_RATIO:
                    oid = by_day[now][entity][1]
                    out.append(
                        (
                            LOCAL_EXTREME_RULE.rule_id,
                            oid,
                            f"×{step:.2f} ({before} → {now}); qolgan {len(steps) - 1} birlikda mediana ×{others:.2f}",
                        )
                    )
    return sorted(out)


# ------------------------------------------------------------------------------------------------------ the report
def report(con: duckdb.DuckDBPyConnection, snapshot_id: str) -> dict[str, Any]:
    from xray.contracts.observations import MarketWatchRequest
    from xray.modules.observations.market_watch import market_watch

    checklist = _checklist(con)
    extremes = []
    for origin in ("observed", "synthetic"):
        out = market_watch(con, snapshot_id, MarketWatchRequest(origin=origin, include_demo=False))
        for group in out.groups:
            for row in group.rows:
                for c in row.changes:
                    if not c.comparable or c.pct_change is None or abs(c.pct_change) < EXTREME_PCT:
                        continue
                    extremes.append(_classify(con, row, c))
    queued = {
        (r[0], r[1]): r[2]
        for r in con.execute("SELECT dataset_id, record_id, rule_id FROM meta.quality_findings").fetchall()
    }
    steps = _historical(con, queued)
    queue = con.execute(
        "SELECT rule_id, dataset_id, count(*), count(*) FILTER (WHERE resulting_state <> 'accepted') "
        "FROM meta.quality_findings GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall()
    counts: dict[str, int] = defaultdict(int)
    for e in extremes:
        counts[e["class"]] += 1
    return {
        "snapshot_id": snapshot_id,
        "built_at": str(con.execute("SELECT built_at FROM meta.snapshot").fetchone()[0]),  # type: ignore[index]
        "threshold_pct": EXTREME_PCT,
        "checklist": checklist,
        "queue": [{"rule_id": r[0], "dataset_id": r[1], "findings": r[2], "held_back": r[3]} for r in queue],
        "extremes_by_class": dict(sorted(counts.items())),
        "extremes": extremes,
        "map_latest_changes": _map_latest(con, queued),
        "historical_steps": steps,
    }


def _series_steps(con: duckdb.DuckDBPyConnection) -> list[tuple[Any, ...]]:
    """Every consecutive step of an entity series on eligible rows: dataset, freq, key, entity, observation id,
    previous day, day, previous price, price, entity type."""
    return con.execute(
        """WITH s AS (
               SELECT o.dataset_id, o.freq, o.product_key, o.price_type, o.entity_id, o.observation_id,
                      o.obs_date, o.price_value AS p, coalesce(e.entity_type, '') AS etype,
                      lag(o.price_value) OVER w AS prev_p, lag(o.obs_date) OVER w AS prev_d
               FROM obs.price_observations o
               LEFT JOIN obs.entities e ON e.dataset_id = o.dataset_id AND e.entity_id = o.entity_id
               WHERE o.eligible AND o.price_value > 0
               WINDOW w AS (PARTITION BY o.dataset_id, o.product_key, o.price_type, o.entity_id
                            ORDER BY o.obs_date, o.observation_id))
           SELECT dataset_id, freq, product_key || '|' || price_type, entity_id, observation_id, prev_d, obs_date,
                  prev_p, p, etype
           FROM s WHERE prev_p IS NOT NULL ORDER BY 1, 3, 4, 7"""
    ).fetchall()


def _historical(con: duckdb.DuckDBPyConnection, queued: dict[tuple[str, str], str]) -> dict[str, Any]:
    """Every within-series step of at least EXTREME_PCT (what a chart draws), per dataset and class:
    queued (a finding names it), seasonal_recurring (monthly: the same series moved the same way into the same
    calendar month in at least 2 other years), across_missing_periods (the source published nothing in between),
    other."""
    rows = _series_steps(con)
    by_series: dict[tuple[str, str, str], list[tuple[date, float]]] = defaultdict(list)
    for ds, _, key, entity, _, _, day, prev_p, p, _ in rows:
        by_series[(ds, key, entity)].append((day, p / prev_p))
    out: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    examples: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ds, freq, key, entity, oid, prev_d, day, prev_p, p, _ in rows:
        step = p / prev_p
        if max(step, 1 / step) < 1 + EXTREME_PCT / 100:
            continue
        up = step > 1
        gap = {"month": 31, "week": 7}.get(freq, 4)
        if (ds, oid) in queued:
            cls = "queued"
        elif (
            freq == "month"
            and sum(
                1
                for d, s in by_series[(ds, key, entity)]
                if d.month == day.month and d.year != day.year and (s >= 1.5 if up else s <= 1 / 1.5)
            )
            >= 2
        ):
            cls = "seasonal_recurring"
        elif (day - prev_d).days > gap:
            cls = "across_missing_periods"
        else:
            cls = "other"
        out[ds][cls] += 1
        if len(examples[f"{ds}:{cls}"]) < 3:
            examples[f"{ds}:{cls}"].append(
                {"key": key, "entity": entity, "from": str(prev_d), "to": str(day), "step": round(step, 3)}
            )
    return {
        "counts": {k: dict(sorted(v.items())) for k, v in sorted(out.items())},
        "examples": dict(examples),
    }


def _map_latest(con: duckdb.DuckDBPyConnection, queued: dict[tuple[str, str], str]) -> dict[str, Any]:
    """The regional map (GET /observations/regions): each unit's change into its series' latest period, for
    regional statistics. A change of at least EXTREME_PCT is queued (local extreme), broad (at least half the units
    moved that far the same way) or local below the queue's threshold."""
    rows = [r for r in _series_steps(con) if r[9] in AGGREGATE_TYPES]
    latest: dict[tuple[str, str], date] = {}
    for ds, _, key, _, _, _, day, _, _, _ in rows:
        latest[(ds, key)] = max(latest.get((ds, key), day), day)
    last = [r for r in rows if r[6] == latest[(r[0], r[2])]]
    moved: dict[tuple[str, str], list[float]] = defaultdict(list)
    for ds, _, key, _, _, _, _, prev_p, p, _ in last:
        moved[(ds, key)].append(p / prev_p)
    counts: dict[str, int] = defaultdict(int)
    for ds, _, key, _, oid, _, _, prev_p, p, _ in last:
        step = p / prev_p
        if max(step, 1 / step) < 1 + EXTREME_PCT / 100:
            continue
        same = sum(1 for s in moved[(ds, key)] if (s >= 1.5 if step > 1 else s <= 1 / 1.5))
        if (ds, oid) in queued:
            counts["queued"] += 1
        elif same * 2 >= len(moved[(ds, key)]):
            counts["broad"] += 1
        else:
            counts["local_below_queue_threshold"] += 1
    return {"units_with_a_latest_change": len(last), "extreme": dict(sorted(counts.items()))}


def _classify(con: duckdb.DuckDBPyConnection, row: Any, c: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "row_id": row.row_id,
        "product": row.product_label,
        "dataset_id": row.dataset_id,
        "data_class": row.data_class.value,
        "freq": row.freq,
        "geography": row.geography,
        "unit": row.price_unit_label,
        "interval": c.interval,
        "from_period": str(c.from_period),
        "to_period": str(c.to_period),
        "from_value": str(c.from_value),
        "to_value": str(c.to_value),
        "pct_change": c.pct_change,
        "entities": c.entities,
        "missing_periods": c.missing_periods,
    }
    reasons: list[str] = []
    ratio = max(float(c.to_value) / float(c.from_value), float(c.from_value) / float(c.to_value))
    power = next((k for k in (10, 100, 1000) if abs(ratio / k - 1) <= POWER_TOLERANCE), None)
    recur = _recurrence(con, row, c)
    if power:
        cls = "suspected_unit_scale"
        reasons.append(f"nisbat ≈{power}")
    elif c.entities >= 3:
        cls = "broad_market_move"
        reasons.append(f"{c.entities} birlikning medianasi o‘zgargan")
    elif recur >= 2:
        cls = "seasonal_recurring"
        reasons.append(f"xuddi shu oyda {recur} boshqa yilda ham ≥{EXTREME_PCT:g}% o‘zgarish")
    else:
        cls = "review"
    if c.missing_periods:
        reasons.append(f"{c.missing_periods} davr kuzatuvsiz oraliq")
    if row.unit is None:
        reasons.append("lot narxi (birlik ko‘rsatilmagan)")
    entry["class"], entry["reasons"] = cls, reasons
    return entry


def _recurrence(con: duckdb.DuckDBPyConnection, row: Any, c: Any) -> int:
    """Other years in which the same series moved at least EXTREME_PCT in the same direction into the same calendar
    month (monthly series): the signature of a seasonal product."""
    if row.freq != "month":
        return 0
    up = c.pct_change > 0
    rows = con.execute(
        """WITH m AS (
               SELECT CAST(date_trunc('month', obs_date) AS DATE) AS period, median(price_value) AS v
               FROM obs.price_observations
               WHERE dataset_id = ? AND product_key = ? AND price_type = ? AND eligible AND price_value > 0
               GROUP BY 1),
           s AS (SELECT period, v, lag(v) OVER (ORDER BY period) AS prev FROM m)
           SELECT period, v / prev FROM s WHERE prev IS NOT NULL""",
        [row.dataset_id, row.product_key, row.price_type],
    ).fetchall()
    return sum(
        1
        for period, step in rows
        if period.month == c.to_period.month
        and period.year != c.to_period.year
        and ((step - 1) * 100 >= EXTREME_PCT if up else (1 / step - 1) * 100 >= EXTREME_PCT)
    )


def _checklist(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """The §20 items as counts over the snapshot (eligible observations unless stated)."""

    def one(sql: str, params: list[Any] | None = None) -> Any:
        return con.execute(sql, params or []).fetchone()[0]  # type: ignore[index]

    units = con.execute(
        "SELECT product_key, count(DISTINCT unit) FROM obs.price_observations GROUP BY 1 HAVING count(DISTINCT unit) > 1"
    ).fetchall()
    types = con.execute(
        "SELECT o.product_key, count(DISTINCT o.price_type) FROM obs.price_observations o GROUP BY 1"
    ).fetchall()
    levels = _cross_dataset_levels(con)
    return {
        "measurement_units": {
            "keys_with_more_than_one_unit": len(units),
            "rows_unit_not_stated": one("SELECT count(*) FROM obs.price_observations WHERE unit = 'unknown'"),
        },
        "kilograms_versus_tons": {
            "cross_dataset_levels": levels,
            "power_of_ten_steps": one(
                "SELECT count(*) FROM meta.quality_findings WHERE rule_id = 'audit20.power_of_ten'"
            ),
        },
        "package_sizes": {
            "lot_price_keys": one(
                "SELECT count(*) FROM norm.product_keys WHERE comparability_notes LIKE '%Bir lot narxi%'"
            ),
        },
        "currency_scaling": {
            "stated_foreign_currency_rows": one(
                "SELECT count(*) FROM meta.quality_findings WHERE rule_id = 'audit20.stated_currency'"
            ),
            "non_uzs_rows": one("SELECT count(*) FROM obs.price_observations WHERE currency <> 'UZS'"),
        },
        "contract_specifications": {
            "per_contract_keys": one(
                "SELECT count(*) FROM norm.product_keys WHERE comparability_notes LIKE '%Alohida shartnoma qatori%'"
            ),
            "conflicting_price_rows": one(
                "SELECT count(*) FROM meta.quality_findings WHERE rule_id = 'conflicting_price'"
            ),
        },
        "incorrect_product_grouping": {
            "local_extremes": one(
                "SELECT count(*) FROM meta.quality_findings WHERE rule_id = 'audit20.local_extreme'"
            ),
            "keys_with_several_source_names": one(
                "SELECT count(*) FROM norm.product_keys WHERE json_array_length(raw_spellings) > 1"
            ),
        },
        "price_type_differences": {
            "keys_with_several_price_types": sum(1 for _, n in types if n > 1),
            "note": "Har bir qator bitta narx turi (min–max juftligi bitta band); turlar hech qachon aralashtirilmaydi.",
        },
        "missing_observations": {
            "published_missing_cells": one("SELECT count(*) FROM ref.observations WHERE is_missing"),
        },
        "zero_values": {
            "rows_price_not_positive": one("SELECT count(*) FROM obs.price_observations WHERE price <= 0"),
        },
        "incorrect_denominators": {
            "note": "O‘zgarish foizi boshlang‘ich davr qiymatiga nisbatan, ikki davrda ham qiymati bor subyektlar "
            "bo‘yicha; boshlang‘ich qiymat nol bo‘lsa o‘zgarish hisoblanmaydi.",
        },
        "duplicate_observations": {
            "same_entity_key_type_day": one(
                "SELECT count(*) FROM (SELECT 1 FROM obs.price_observations GROUP BY dataset_id, entity_id, "
                "product_key, price_type, obs_date, observation_id HAVING count(*) > 1)"
            ),
        },
        "synthetic_data_contamination": {
            "datasets_by_class": dict(
                con.execute("SELECT provenance, count(*) FROM meta.datasets GROUP BY 1 ORDER BY 1").fetchall()
            ),
            "mixed_class_datasets": one(
                "SELECT count(*) FROM (SELECT dataset_id FROM obs.price_observations GROUP BY 1 "
                "HAVING count(DISTINCT data_class) > 1)"
            ),
        },
    }


def _cross_dataset_levels(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """For a product published in one unit by several observed datasets: each dataset's median over its latest
    period, and the ratio of the largest to the smallest (a kg/t or package error shows as ~1000 or ~10)."""
    rows = con.execute(
        """WITH last AS (
               SELECT dataset_id, product_id, unit, max(obs_date) AS d FROM obs.price_observations
               WHERE eligible AND unit <> 'unknown' AND data_class <> 'synthetic_evaluation' GROUP BY 1, 2, 3),
           v AS (
               SELECT o.dataset_id, o.product_id, o.unit, median(o.price_value) AS m
               FROM obs.price_observations o JOIN last l USING (dataset_id, product_id, unit)
               WHERE o.eligible AND o.obs_date >= l.d - INTERVAL 31 DAY GROUP BY 1, 2, 3)
           SELECT product_id, unit, list(dataset_id ORDER BY dataset_id), list(m ORDER BY dataset_id)
           FROM v GROUP BY 1, 2 HAVING count(*) > 1 ORDER BY 1, 2"""
    ).fetchall()
    return [
        {
            "product_id": r[0],
            "unit": r[1],
            "datasets": r[2],
            "medians": [round(x, 2) for x in r[3]],
            "max_over_min": round(max(r[3]) / min(r[3]), 2),
        }
        for r in rows
    ]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__)
        return 2
    con = duckdb.connect(args[0], read_only=True)
    try:
        snapshot_id = con.execute("SELECT snapshot_id FROM meta.snapshot").fetchone()[0]  # type: ignore[index]
        out = report(con, snapshot_id)
    finally:
        con.close()
    Path(args[1]).write_text(
        json.dumps(out, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: out[k] for k in ("snapshot_id", "extremes_by_class", "queue")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
