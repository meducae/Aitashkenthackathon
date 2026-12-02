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
        " 'executed_transactions', ?, ?, ?, ?)",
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
    build_aggregates(con, DATASET)
    con.close()
    return TRUTH
