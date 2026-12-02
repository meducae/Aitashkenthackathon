"""Deterministic synthetic fixture snapshot for automated tests only (provenance `synthetic_evaluation`).

It satisfies the snapshot contract and contains documented patterns with a ground truth, so analytics, screening and
analyst tests can assert exact behaviour without the organizer registry:

  cement~fx000001 (t, 8 sellers S1..S8, 3 regions), weekly from 2025-01-06 for 70 weeks, two deals a week each:
    * week 20: common market shock, every seller +5 %
    * week 30: single jump, S8 +15 % for that week only
    * week 40: group-specific move, S1 S2 S3 +6 %, the others flat (independent control S4..S7)
    * week 48: the same group S1 S2 S3 +4 % again (repetition), control flat
    * weeks 50-55: S7 has no deals (coverage gap)
  flour~fx000002 (t, 5 sellers F1..F5): smooth trend only (no events): a negative control for detectors
  5 % of deals annulled; 2 deals quarantined with absurd prices (excluded from eligible aggregates).

Never used outside tests: the dataset id is `fixture_registry` and every meta row says it is synthetic."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb
import numpy as np

from xray.warehouse.aggregates import build_aggregates
from xray.warehouse.contract import CONTRACT_VERSION, create_contract_tables

DATASET = "fixture_registry"
START = date(2025, 1, 6)
WEEKS = 70
CEMENT = "cement~fx000001"
FLOUR = "flour~fx000002"


@dataclass(frozen=True)
class FixtureTruth:
    dataset_id: str = DATASET
    cement: str = CEMENT
    flour: str = FLOUR
    common_shock_week: date = START + timedelta(weeks=20)
    single_jump_week: date = START + timedelta(weeks=30)
    single_jump_seller: str = "900000008"
    group_weeks: tuple[date, ...] = (START + timedelta(weeks=40), START + timedelta(weeks=48))
    group_sellers: tuple[str, ...] = ("900000001", "900000002", "900000003")
    control_sellers: tuple[str, ...] = ("900000004", "900000005", "900000006", "900000007")
    gap_seller: str = "900000007"
    gap_weeks: tuple[date, ...] = field(
        default_factory=lambda: tuple(START + timedelta(weeks=w) for w in range(50, 56))
    )
    quarantined_deals: tuple[str, ...] = ("F-Q-1", "F-Q-2")
    # Daily exchange-style range series (obs layer, dataset fixture_uzex_daily), sugar, 4 enterprises, 120 weekdays
    # from 2025-01-06; trading day index 50 is a holiday (non-trading for everyone).
    daily_dataset: str = "fixture_uzex_daily"
    sugar: str = "sugar~fx000003"
    daily_start: date = START
    persistent_entity: str = "E1"  # +1 % on 5 consecutive trading days from trading day 30 (strict episode)
    persistent_days: tuple[int, ...] = (30, 31, 32, 33, 34)
    sudden_entity: str = "E2"  # +8 % on trading day 60, flat otherwise
    sudden_day: int = 60
    gap_entity: str = "E3"  # flat, no observations on trading days 40-44 (missing, not unchanged)
    gap_days: tuple[int, ...] = (40, 41, 42, 43, 44)
    reduction_entity: str = "E4"  # -3 % on trading day 80
    reduction_day: int = 80
    holiday_index: int = 50


TRUTH = FixtureTruth()
REGIONS = [
    ("toshkent_shahri", "Toshkent shahri", "г. Ташкент", "Тошкент шаҳри", "UZ-TK"),
    ("samarqand", "Samarqand viloyati", "Самаркандская область", "Самарқанд вилояти", "UZ-SA"),
    ("fargona", "Farg‘ona viloyati", "Ферганская область", "Фарғона вилояти", "UZ-FA"),
]


def _monday(week: int) -> date:
    return START + timedelta(weeks=week)


def build_fixture_snapshot(path: Path) -> FixtureTruth:
    if path.exists():
        path.unlink()
    con = duckdb.connect(str(path))
    create_contract_tables(con)
    rng = np.random.default_rng(20261202)
    con.execute(
        "INSERT INTO meta.snapshot VALUES ('snp_fixture', ?, 'test', ?, ?, '{}')",
        [datetime(2026, 12, 2, tzinfo=UTC), CONTRACT_VERSION, json.dumps({"fixture": True})],
    )
    for r in REGIONS:
        con.execute("INSERT INTO norm.regions VALUES (?,?,?,?,?)", list(r))
    con.execute(
        "INSERT INTO norm.products VALUES ('cement','Sement','Цемент','Цемент','252329','Qurilish','Qurilish','Sanoat')"
    )
    con.execute(
        "INSERT INTO norm.products VALUES ('flour','Un','Мука','Ун','110100','Oziq-ovqat','Oziq-ovqat','Oziq-ovqat')"
    )

    sellers = {CEMENT: [f"90000000{i}" for i in range(1, 9)], FLOUR: [f"91000000{i}" for i in range(1, 6)]}
    buyers = [f"95{i:07d}" for i in range(1, 21)]
    for i, inn in enumerate(sellers[CEMENT] + sellers[FLOUR]):
        con.execute(
            "INSERT INTO norm.participants VALUES (?,?,?,?,?,?,?,?,?)",
            [
                DATASET,
                inn,
                f"Sinov sotuvchi {i + 1}",
                REGIONS[i % 3][0],
                "Ishlab chiqaruvchi",
                "seller",
                True,
                f"SINOV SOTUVCHI {i + 1}",
                f"SINOV SOTUVCHI {i + 1}",
            ],
        )
    for i, inn in enumerate(buyers):
        con.execute(
            "INSERT INTO norm.participants VALUES (?,?,?,?,?,?,?,?,?)",
            [
                DATASET,
                inn,
                f"Sinov xaridor {i + 1}",
                REGIONS[i % 3][0],
                "Savdo",
                "buyer",
                True,
                f"SINOV XARIDOR {i + 1}",
                f"SINOV XARIDOR {i + 1}",
            ],
        )
    con.execute(
        "INSERT INTO norm.brokers VALUES (?, 'BK001', 'Sinov broker', '999999999', 'toshkent_shahri')",
        [DATASET],
    )

    deal_no = 0
    rows = []
    for key, base, names in ((CEMENT, 1_000_000.0, sellers[CEMENT]), (FLOUR, 3_500_000.0, sellers[FLOUR])):
        product_id = key.split("~")[0]
        contract_rows = []
        product_deal_no = 0  # counter within this product: the quarantine positions refer to it
        for s_idx, inn in enumerate(names):
            contract_id = f"{product_id[:2].upper()}{s_idx + 1:03d}"
            region = REGIONS[s_idx % 3][0]
            contract_rows.append((contract_id, inn, region))
            level = base * (1 + 0.02 * s_idx)
            for week in range(WEEKS):
                monday = _monday(week)
                factor = 1.0 + 0.0015 * week
                if key == CEMENT:
                    if week >= 20:
                        factor *= 1.05
                    if inn in TRUTH.group_sellers and week >= 40:
                        factor *= 1.06
                    if inn in TRUTH.group_sellers and week >= 48:
                        factor *= 1.04
                    if inn == TRUTH.single_jump_seller and week == 30:
                        factor *= 1.15
                    if inn == TRUTH.gap_seller and monday in TRUTH.gap_weeks:
                        continue
                for day in (0, 2):
                    deal_no += 1
                    product_deal_no += 1
                    deal_date = monday + timedelta(days=day)
                    start = round(level * factor * (1 + rng.normal(0, 0.002)), 2)
                    premium = 0.0 if rng.random() < 0.35 else abs(rng.normal(0.01, 0.005))
                    unit_price = round(start * (1 + premium), 2)
                    qty = int(rng.integers(20, 120))
                    amount = Decimal(str(round(unit_price * qty, 2)))
                    annulled = rng.random() < 0.05
                    deal_id = f"F{deal_no:06d}"
                    state = "accepted"
                    if key == FLOUR and product_deal_no in (5, 77):
                        # Realized deals with absurd prices: excluded by default, visible with reliability=all.
                        deal_id = TRUTH.quarantined_deals[0 if product_deal_no == 5 else 1]
                        unit_price *= 40
                        amount = Decimal(str(round(unit_price * qty, 2)))
                        state = "quarantined"
                        annulled = False
                    buyer = buyers[int(rng.integers(0, len(buyers)))]
                    rows.append(
                        [
                            DATASET,
                            deal_id,
                            deal_date,
                            datetime(
                                deal_date.year, deal_date.month, deal_date.day, 10, 30, tzinfo=UTC
                            ).replace(tzinfo=None),
                            monday,
                            deal_date.replace(day=1),
                            date(deal_date.year, 3 * ((deal_date.month - 1) // 3) + 1, 1),
                            "english",
                            "domestic",
                            "spot",
                            "annulled" if annulled else "executed",
                            not annulled,
                            contract_id,
                            product_id,
                            key,
                            inn,
                            buyer,
                            "BK001",
                            "BK001",
                            region,
                            REGIONS[(s_idx + 1) % 3][0],
                            qty,
                            Decimal("1"),
                            "тонна",
                            Decimal(qty),
                            Decimal(qty),
                            "UZS",
                            amount,
                            None,
                            amount,
                            Decimal(str(start)),
                            float(start),
                            float(unit_price),
                            unit_price / start,
                            premium == 0.0,
                            None if annulled else deal_date + timedelta(days=2),
                            None if annulled else deal_date + timedelta(days=7),
                            None if annulled else qty,
                            state,
                            (not annulled) and state == "accepted",
                            [] if state == "accepted" else ["Q01_price_outlier"],
                            "fixture",
                            deal_no,
                            f"sha{deal_no:08d}",
                        ]
                    )
        for contract_id, inn, region in contract_rows:
            con.execute(
                "INSERT INTO norm.contracts VALUES (?,?,?,?,?,?,?, 'UZS', NULL, 1, 'тонна', 'english', 'domestic', 'spot',"
                " 3, 14, 'EXW', NULL, ?, ?, 'fixture', 1)",
                [
                    DATASET,
                    contract_id,
                    product_id,
                    key,
                    f"{product_id} (sinov)",
                    inn,
                    region,
                    START,
                    _monday(WEEKS),
                ],
            )
    con.executemany(f"INSERT INTO norm.deals VALUES ({', '.join(['?'] * 44)})", rows)

    for key, product_id, label in ((CEMENT, "cement", "Sement (sinov)"), (FLOUR, "flour", "Un (sinov)")):
        stats = con.execute(
            "SELECT count(*), count(DISTINCT seller_inn), min(deal_date), max(deal_date) FROM norm.deals "
            "WHERE product_key = ?",
            [key],
        ).fetchone()
        assert stats is not None
        con.execute(
            "INSERT INTO norm.product_keys VALUES (?,?,?,?,?,?, 't', 'so‘m/t', 'domestic', 'spot', ?, ?, ?, ?, ?, ?)",
            [
                key,
                DATASET,
                product_id,
                label,
                label,
                json.dumps({"fixture": True}),
                json.dumps([label]),
                stats[0],
                stats[1],
                stats[2],
                stats[3],
                json.dumps([]),
            ],
        )

    n = con.execute("SELECT count(*), min(deal_date), max(deal_date) FROM norm.deals").fetchone()
    assert n is not None
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, 'fixture', 'Sinov uchun sun’iy reyestr', 'synthetic_evaluation',"
        " 'executed_transactions', ?, ?, ?, ?, NULL)",
        [DATASET, n[1], n[2], n[0], json.dumps(["Faqat avtomatik testlar uchun sun’iy ma’lumot."])],
    )
    con.execute(
        "INSERT INTO meta.quality_rules VALUES ('Q01_price_outlier', ?, 'Narx chegaradan tashqarida', 'B', 'high',"
        " true, 2, 'fixture')",
        [DATASET],
    )
    for deal_id in TRUTH.quarantined_deals:
        con.execute(
            "INSERT INTO meta.quality_findings VALUES ('Q01_price_outlier', ?, ?, 'narx 40x', NULL, NULL,"
            " 'quarantined')",
            [DATASET, deal_id],
        )
    con.execute(
        "INSERT INTO ref.series VALUES ('fixture_flour_retail', 'fixture_reference', 'synthetic_evaluation',"
        " 'Un, chakana o‘rtacha (sinov)', NULL, NULL, 'so‘m/kg', 'UZS', 'month', 'toshkent_shahri', NULL, NULL,"
        " 'average_retail', 'flour', NULL, '[]')"
    )
    for m in range(16):
        period = date(2025 + (m // 12), (m % 12) + 1, 1)
        con.execute(
            "INSERT INTO ref.observations VALUES ('fixture_flour_retail', ?, ?, false, NULL, 'fixture', ?)",
            [period, Decimal(str(4800 + 25 * m)), m + 1],
        )
    # The registry's own (synthetic) USD/UZS rates: a smooth path with one 4 % step at week 30, so exchange-rate
    # drivers can be tested. Never mixed with real CBU rates.
    rate_day = START - timedelta(days=7)
    rate = 12_600.0
    while rate_day <= START + timedelta(weeks=WEEKS):
        weeks_in = (rate_day - START).days // 7
        rate = 12_600.0 * (1 + 0.0004 * max(0, (rate_day - START).days)) * (1.04 if weeks_in >= 30 else 1.0)
        con.execute(
            "INSERT INTO norm.fx_rates VALUES (?, ?, 'USD', ?)",
            [DATASET, rate_day, Decimal(str(round(rate, 2)))],
        )
        con.execute(
            "INSERT INTO obs.factor_observations VALUES (?, 'synthetic_evaluation', 'usd_uzs', ?, 'rate_day', ?, "
            "'UZS per USD', NULL, 'fixture_fx', ?)",
            [DATASET, rate_day, round(rate, 2), (rate_day - START).days + 8],
        )
        rate_day += timedelta(days=1)
    build_aggregates(con, DATASET)
    _add_obs_layer(con)
    con.close()
    return TRUTH


def seller_code(inn: str) -> str:
    """Display code for a synthetic or pseudonymised seller: never a name that could be a real enterprise."""
    import hashlib

    return "S-" + hashlib.sha256(inn.encode()).hexdigest()[:6]


def trading_days(n: int, start: date, holiday_index: int) -> list[date]:
    """Weekdays from `start`; the holiday occupies the weekday after trading day holiday_index - 1."""
    days: list[date] = []
    d = start
    skipped = False
    while len(days) < n:
        if d.weekday() < 5:
            if len(days) == holiday_index and not skipped:
                skipped = True  # this weekday is a non-trading holiday
            else:
                days.append(d)
        d += timedelta(days=1)
    return days


def _add_obs_layer(con: duckdb.DuckDBPyConnection) -> None:
    t = TRUTH
    # Registry deals as observations: one executed and one initial_offered row per realized deal.
    con.execute("""
        INSERT INTO obs.entities
        SELECT DISTINCT dataset_id, seller_inn, 'enterprise', 'S-' || substr(sha256(seller_inn), 1, 6), seller_inn,
               false, region_id, NULL, false
        FROM norm.deals
    """)
    for price_type, column in (
        ("executed", "unit_price_uzs_norm"),
        ("initial_offered", "start_price_uzs_norm"),
    ):
        con.execute(f"""
            INSERT INTO obs.price_observations
            SELECT dataset_id, 'synthetic_evaluation', 'fixture', deal_id || ':{price_type}', deal_date, deal_ts, 'day',
                   seller_inn, seller_inn, NULL, product_id, product_key, product_key, 'exchange', contract_form,
                   auction_type, segment, region_id, NULL, '{price_type}', CAST({column} AS DECIMAL(18,4)), {column},
                   'UZS', 't', 'so‘m/t', qty_norm, 't', NULL, reliability_state, eligible, _file_id, _line
            FROM norm.deals WHERE is_realized
        """)
    con.execute("""
        INSERT INTO obs.supply_observations
        SELECT dataset_id, 'synthetic_evaluation', 'fixture', 'supply:' || deal_id, deal_date, 'day', seller_inn,
               seller_inn, product_key, 'exchange', qty_norm, CASE WHEN is_realized THEN qty_norm ELSE 0 END, 't',
               _file_id, _line
        FROM norm.deals
    """)
    # Daily range series with a documented ground truth.
    days = trading_days(120, t.daily_start, t.holiday_index)
    calendar_end = days[-1]
    d = t.daily_start
    while d <= calendar_end:
        con.execute(
            "INSERT INTO obs.trading_calendar VALUES ('fixture_exchange', ?, ?, 'official_schedule')",
            [d, d in set(days)],
        )
        d += timedelta(days=1)
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, 'fixture', 'Sinov: kunlik narx oralig‘i (sun’iy)',"
        " 'synthetic_evaluation', 'exchange_price_range', ?, ?, 0, ?, 'fixture_exchange')",
        [t.daily_dataset, days[0], days[-1], json.dumps(["Faqat avtomatik testlar uchun sun’iy ma’lumot."])],
    )
    bases = {"E1": 12_000_000.0, "E2": 12_400_000.0, "E3": 12_200_000.0, "E4": 12_600_000.0}
    line = 0
    for entity, base in bases.items():
        con.execute(
            "INSERT INTO obs.entities VALUES (?, ?, 'enterprise', ?, ?, false, 'toshkent_viloyati', NULL, false)",
            [t.daily_dataset, entity, f"Sinov korxona {entity}", entity],
        )
        level = base
        for i, day in enumerate(days):
            if entity == t.persistent_entity and i in t.persistent_days:
                level *= 1.01
            if entity == t.sudden_entity and i == t.sudden_day:
                level *= 1.08
            if entity == t.reduction_entity and i == t.reduction_day:
                level *= 0.97
            if entity == t.gap_entity and i in t.gap_days:
                continue
            for price_type, factor in (("range_min", 1.0), ("range_max", 1.004)):
                line += 1
                value = round(level * factor, 2)
                con.execute(
                    "INSERT INTO obs.price_observations VALUES (?, 'synthetic_evaluation', 'fixture', ?, ?, NULL, 'day',"
                    " ?, ?, NULL, 'sugar', ?, 'Shakar TS-2, 50 kg (sinov)', 'exchange', 'spot', NULL, 'domestic',"
                    " 'toshkent_viloyati', NULL, ?, ?, ?, 'UZS', 't', 'so‘m/t', NULL, NULL, NULL, 'accepted', true,"
                    " 'fixture_daily', ?)",
                    [
                        t.daily_dataset,
                        f"{entity}:{day.isoformat()}:{price_type}",
                        day,
                        entity,
                        entity,
                        t.sugar,
                        price_type,
                        Decimal(str(value)),
                        value,
                        line,
                    ],
                )
    con.execute("UPDATE meta.datasets SET rows = ? WHERE dataset_id = ?", [line, t.daily_dataset])
    # A synthetic factor series (never mixed with real CBU rates).
    for i, day in enumerate(days):
        con.execute(
            "INSERT INTO obs.factor_observations VALUES (?, 'synthetic_evaluation', 'usd_uzs', ?, 'day', ?,"
            " 'UZS per USD', NULL, 'fixture_factor', ?)",
            [t.daily_dataset, day, 12_700.0 + 2.5 * i, i + 1],
        )
    for registry, entry, position, name, product in (
        ("essential_goods", "fixture-b-9", "9", "Shakar", "sugar"),
        ("essential_goods", "fixture-b-1", "1", "Bug‘doy va un", "flour"),
        ("exchange_listed", "fixture-a-15", "15", "Цемент", "cement"),
        ("exchange_listed", "fixture-a-17", "17", "Шакар", "sugar"),
    ):
        con.execute(
            "INSERT INTO obs.monitored_products VALUES (?, ?, ?, ?, ?, 'verified_from_source', 'fixture', NULL,"
            " NULL)",
            [registry, entry, position, name, product],
        )
