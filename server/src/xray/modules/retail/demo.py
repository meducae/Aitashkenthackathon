"""Retail demo (decision 53): labelled synthetic chains, branches, products and listings, dataset `demo_retail`, class
synthetic_evaluation, badge "Namuna ma’lumot". No Uzbek retailer has given us an export and no source permits
collection (data/reference/SOURCES.md), so the retail workspace runs on this sample until an authorized export is
uploaded. Nothing here is read from a real retailer; it is never mixed with observed classes.

Registered by xray-data in `xray.modules.sources.catalog.DEMO_GENERATORS` as id "fiscal.retail_demo", entry
"xray.modules.retail.demo:generate". The data goes through the same engines as a real export: identity.propose for
the links, snapshot.write for every table, so the demo exercises what a real upload would.

The sample is built to show each rule of directive 09 §6 once (Workflows C and D):
  identity     the same GTIN at two chains in Latin and Cyrillic (EXACT_PRODUCT_MATCH); 1 kg and 5 kg packs (two
               identities, one unit price); a product without identifiers matched by rule (COMPARABLE_UNIT_PRICE);
               a GTIN listed with another package (not confirmed); an ambiguous name, a name without a package and a
               misspelt name (review queue); an invalid check digit; a rule match an analyst rejected
  promotion    an ending that returns to the regular price; one followed by a structural increase; a stated regular
               price above every observed one (inflated reference)
  availability a stated stockout; a failed collection run (COLLECTION_FAILED, never unavailable); a partial run
               (UNKNOWN); a product dropped from a complete listing (NOT_LISTED); decline before an increase
  geography    branch prices, a chain catalogue price and a regional catalogue price, never copied to branches
Prices are invented round numbers (so‘m per package), not read from any source. Deterministic: ctx.anchor and
ctx.rng only.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Protocol

import duckdb

from xray.contracts.retail import DEMO_DATASET
from xray.core.timeutil import TASHKENT
from xray.modules.retail import gtin, identity, packs, snapshot
from xray.modules.retail.identity import ProductFacts
from xray.modules.retail.snapshot import LinkIn, ObservationIn, RetailInputs, RunIn

GENERATOR_ID = "fiscal.retail_demo"
SOURCE_ID = f"demo:{GENERATOR_ID}"
DATA_CLASS = "synthetic_evaluation"
DAYS = 60
HUNDRED = Decimal(100)


class DemoContext(Protocol):
    anchor: date

    def rng(self, *parts: str) -> random.Random: ...


@dataclass(frozen=True)
class Chain:
    id: str
    scope: str  # branch | chain | region
    branches: tuple[tuple[str, str], ...]  # (branch id, region id); empty for chain and region scope
    region_id: str | None
    listing_complete: bool


CHAINS = (
    Chain("NAMUNA-A", "branch", (("A-01", "toshkent_shahri"), ("A-02", "toshkent_shahri"), ("A-03", "samarqand")),
          None, True),
    Chain("NAMUNA-B", "chain", (), None, True),
    Chain("NAMUNA-C", "region", (), "toshkent_viloyati", False),
)  # fmt: skip
BRANCH_FACTOR = {
    "A-01": Decimal("1.00"),
    "A-02": Decimal("1.02"),
    "A-03": Decimal("0.97"),
    "": Decimal("1.00"),
}


def _gtin(n: int, *, valid: bool = True) -> str:
    """A GTIN-13 under GS1 prefix 952, reserved for demonstrations; never a real product's number."""
    full = gtin.with_check_digit(f"{gtin.DEMO_PREFIX}{n:09d}")
    if valid:
        return full
    return full[:-1] + str((int(full[-1]) + 1) % 10)


@dataclass(frozen=True)
class Item:
    chain: str
    sku: str
    name: str
    brand: str | None
    gtin: str | None
    quantity: str | None
    unit: str | None
    price: int  # regular so‘m per package (invented)
    review: str = ""  # confirm | reject: the seeded analyst decision on its catalogue proposal; "" leaves it


ITEMS = (
    Item("NAMUNA-A", "A100", "Namuna shakar 1 kg", "Namuna", _gtin(1001), "1", "kg", 14_500, "confirm"),
    Item("NAMUNA-A", "A101", "Namuna shakar 5 kg", "Namuna", _gtin(1005), "5", "kg", 69_000, "confirm"),
    Item("NAMUNA-A", "A200", "Kungaboqar yog‘i 1 l", "Namuna", _gtin(2001), "1", "l", 24_000, "confirm"),
    Item("NAMUNA-A", "A201", "Paxta yog‘i 1 l", "Namuna", _gtin(2101), "1", "l", 21_000, "confirm"),
    Item("NAMUNA-A", "A300", "Un oliy nav 2 kg", "Namuna", _gtin(3002), "2", "kg", 15_000, "confirm"),
    Item("NAMUNA-A", "A400", "Guruch Lazer 1 kg", "Namuna", _gtin(4001), "1", "kg", 22_000, "confirm"),
    Item("NAMUNA-A", "A401", "Guruch Devzira 1 kg", "Namuna", _gtin(4101), "1", "kg", 32_000, "confirm"),
    Item("NAMUNA-A", "A900", "Yog‘ 1 l", None, None, "1", "l", 23_000),
    Item("NAMUNA-B", "B-17", "Сахар Namuna 1 кг", "Namuna", _gtin(1001), None, None, 14_900),
    Item("NAMUNA-B", "B-21", "Масло подсолнечное 1 л", "Namuna", _gtin(2001), None, None, 24_500),
    Item("NAMUNA-B", "B-30", "Tuxum 10 dona", "Namuna", _gtin(5010), "10", "dona", 18_000, "confirm"),
    Item("NAMUNA-B", "B-44", "Sariyog‘ 200 g", "Namuna", _gtin(6200), "200", "g", 21_000, "confirm"),
    Item("NAMUNA-B", "B-50", "Shakarr qum 1 kg", None, None, None, None, 14_200, "confirm"),
    Item("NAMUNA-B", "B-51", "Shakar rafinad", None, None, None, None, 16_000),
    Item("NAMUNA-B", "B-60", "Olma sharbati 1 l", None, None, None, None, 17_000, "reject"),
    Item("NAMUNA-C", "c1", "Shakar 1 kg", None, None, "1", "kg", 14_700, "confirm"),
    Item("NAMUNA-C", "c2", "Namuna shakar 900 g", "Namuna", _gtin(1001), "900", "g", 13_800),
    Item("NAMUNA-C", "c3", "Guruch 1 kg", None, _gtin(4201, valid=False), "1", "kg", 21_500, "confirm"),
    Item("NAMUNA-C", "c4", "Gurch 1 kg", None, None, "1", "kg", 21_900),
)  # fmt: skip
REASONS = {
    "confirm": "Namuna: tahlilchi tekshiruvi (sintetik) — nom, qadoq va birlik katalog tovariga mos.",
    "reject": "Namuna: tahlilchi tekshiruvi (sintetik) — olma sharbati olma emas, birlik ham boshqa.",
}

# Scenario days (0 = the first of DAYS, DAYS - 1 = the anchor)
PROMO_DAYS = range(20, 27)
RICE_UP_FROM = 27
EGGS_PROMO = range(40, 47)
FLOUR_LIMITED, FLOUR_OUT, FLOUR_UP_FROM = range(30, 34), range(34, 37), 37
OIL_STOCKOUT = range(10, 13)
B_FAILED_DAY = 45
C_PARTIAL_DAY = 50
BUTTER_DELISTED_FROM = 52


def _round(value: Decimal) -> Decimal:
    return (value / HUNDRED).quantize(Decimal(1)) * HUNDRED


@dataclass(frozen=True)
class Listing:
    regular: Decimal
    promo: Decimal | None
    status: str


def _listing(item: Item, branch: str, d: int, drift: tuple[int, Decimal] | None) -> Listing | None:
    """The day's listing of an item at a branch ('' for chain and region scope), or None when not listed."""
    regular = _round(Decimal(item.price) * BRANCH_FACTOR[branch])
    if drift is not None and d >= drift[0]:
        regular = _round(regular * drift[1])
    status = "AVAILABLE"
    promo: Decimal | None = None
    if item.sku in ("A400", "A401") and d in PROMO_DAYS:
        promo = _round(regular * Decimal("0.85"))
    if item.sku == "A401" and d >= RICE_UP_FROM:
        regular = _round(regular * Decimal("1.12"))
    if item.sku == "B-30" and d in EGGS_PROMO:
        return Listing(Decimal(22_000), Decimal(17_900), status)
    if item.sku == "A300" and branch == "A-02":
        if d in FLOUR_LIMITED:
            status = "LIMITED_AVAILABILITY"
        elif d in FLOUR_OUT:
            status = "UNAVAILABLE"
        elif d >= FLOUR_UP_FROM:
            regular = _round(regular * Decimal("1.10"))
    if item.sku == "A200" and branch == "A-03" and d in OIL_STOCKOUT:
        status = "UNAVAILABLE"
    if item.sku == "B-44" and d >= BUTTER_DELISTED_FROM:
        return None
    if item.chain == "NAMUNA-C" and d == C_PARTIAL_DAY and item.sku != "c1":
        return None
    return Listing(regular, promo, status)


SCENARIO_SKUS = frozenset({"A300", "A400", "A401", "B-30"})


def inputs(ctx: DemoContext) -> RetailInputs:
    start = ctx.anchor - timedelta(days=DAYS - 1)
    out = RetailInputs()
    facts: dict[str, ProductFacts] = {}
    for item in ITEMS:
        sp_id = f"namuna:{item.chain}:{item.sku}"
        facts[sp_id] = ProductFacts(sp_id, SOURCE_ID, item.chain, item.sku, gtin.parse(item.gtin), item.brand,
                                    item.name, packs.read(item.quantity, item.unit, item.name))  # fmt: skip
    out.products = facts
    decided_at = datetime.combine(ctx.anchor - timedelta(days=2), time(15, 0), tzinfo=TASHKENT)
    by_sku = {f"namuna:{i.chain}:{i.sku}": i for i in ITEMS}
    seen: list[ProductFacts] = []
    n = 0
    for sp_id, p in facts.items():
        same = [o for o in seen if p.gtin.gtin14 and o.gtin.gtin14 == p.gtin.gtin14]
        seen.append(p)
        for proposal in identity.propose(p, same):
            n += 1
            review = by_sku[sp_id].review if proposal.relation == "COMPARABLE_UNIT_PRICE" else ""
            status = {"confirm": "confirmed", "reject": "rejected"}.get(review, proposal.initial_status)
            evidence = {**proposal.evidence, **({"review_reason": REASONS[review]} if review else {})}
            out.links.append(LinkIn(
                f"namuna-link-{n:03d}", sp_id, proposal.relation, proposal.target_kind, proposal.target_id,
                proposal.product_id, proposal.norm_unit, proposal.method, proposal.score, evidence, status,
                decided_at if review else None,
            ))  # fmt: skip
    drifts: dict[tuple[str, str], tuple[int, Decimal] | None] = {}
    for item in ITEMS:
        chain = next(c for c in CHAINS if c.id == item.chain)
        for branch in [b for b, _ in chain.branches] or [""]:
            rng = ctx.rng("drift", item.sku, branch)
            change = rng.random() < 0.4 and item.sku not in SCENARIO_SKUS
            drifts[(item.sku, branch)] = (rng.randrange(5, DAYS - 5), Decimal(rng.choice(("1.03", "0.98", "1.04")))) \
                if change else None  # fmt: skip
    for chain in CHAINS:
        items = [i for i in ITEMS if i.chain == chain.id]
        for d in range(DAYS):
            day = start + timedelta(days=d)
            run_id = f"namuna-run-{chain.id[-1].lower()}-{day:%Y%m%d}"
            failed = chain.id == "NAMUNA-B" and d == B_FAILED_DAY
            partial = chain.id == "NAMUNA-C" and d == C_PARTIAL_DAY
            status = "failed" if failed else "partial" if partial else "complete"
            out.runs.append(RunIn(
                run_id, chain.id, "demo", None, None, status, chain.listing_complete and status == "complete",
                None, False, "Namuna: yig‘ish urinishi muvaffaqiyatsiz (sintetik nosozlik)" if failed else None, day,
            ))  # fmt: skip
            if failed:
                continue
            row = 0
            observed = datetime.combine(day, time(9, 0), tzinfo=TASHKENT)
            for item in items:
                for branch, region in chain.branches or (("", chain.region_id),):
                    listing = _listing(item, branch, d, drifts[(item.sku, branch)])
                    if listing is None:
                        continue
                    row += 1
                    out.observations.append(ObservationIn(
                        f"namuna-obs-{chain.id[-1].lower()}-{day:%Y%m%d}-{item.sku}-{branch or 'x'}", run_id,
                        f"namuna:{chain.id}:{item.sku}", row, None, branch, chain.scope, region, listing.regular,
                        listing.promo, "promotion" if listing.promo is not None else "regular",
                        None, None, listing.status, observed, observed + timedelta(minutes=5), None,
                    ))  # fmt: skip
    return out


def write_demo(con: duckdb.DuckDBPyConnection, ctx: DemoContext) -> dict[str, Any]:
    stats = snapshot.write(con, inputs(ctx), dataset_id=DEMO_DATASET, data_class=DATA_CLASS, source_id=SOURCE_ID,
                           data_origin="demo", register=False)  # fmt: skip
    return {"dataset_id": DEMO_DATASET, "rows": stats.price_rows, "period_start": stats.period_start,
            "period_end": stats.period_end, "notes": snapshot.NOTES[DEMO_DATASET]}  # fmt: skip


def generate(con: duckdb.DuckDBPyConnection, ctx: DemoContext) -> list[Any]:
    """The demo stage's entry (xray.warehouse.build.demo, xray-data)."""
    from xray.warehouse.build.demo import DemoOut  # type: ignore[import-not-found,unused-ignore]

    out = write_demo(con, ctx)
    return [
        DemoOut(out["dataset_id"], out["rows"], out["period_start"], out["period_end"], tuple(out["notes"]))
    ]
