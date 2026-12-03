"""Namuna ma’lumot (decision 53): a seeded synthetic receipt sample that shows /cheklar at work while a path has no
real receipts. Its class is synthetic_evaluation, every surface labels it, and it is never presented as real.

The receipts are synthetic; the processing is the real one. A seeded generator builds canonical receipts
(canon.CanonReceipt). The integrity engine (integrity.evaluate, state_for) gives their signals and states, and the
integrity summary is built by the same function as for stored receipts. The snapshot projection (snapshot.write)
puts the sale lines into an in-memory DuckDB snapshot of their own, over which the fiscal analytics (series,
sampling, impact) compute the price band. Nothing is written to the fiscal.* tables, the object store or the shared
analytical snapshot, so the sample never mixes with observed receipts. Its dataset is not in
privacy.MODEL_SAFE_DATASETS, so nothing of it reaches the model provider (decision 43).

Identifiers are plainly synthetic.
- Every merchant, terminal (FM), receipt number and fiscal sign starts with NAMUNA-. Branches are numbered (F01…)
  under their synthetic merchant, and printed product names start with NAMUNA.
- No identifier holds a run of 9 or more digits, so nothing looks like a tax number or a real fiscal sign.
- The MXIK codes are six-digit placeholders starting with 000, not catalogue codes.
- There are no QR links, no tax numbers and no VAT: a VAT rate is never assumed.

Deterministic: one seed, fixed purchase days (16–29 November 2026) and a fixed delivery time. Nothing reads the
clock except the computed_at stamps of the analytic results.

Planted cases. The real engine finds each one, and tests/fiscal/test_fiscal_demo.py asserts them:
  FV04  JAMI differs from the sum of the lines                         -> quarantined
  FV08  purchase time after the delivery time                          -> rejected
  FC02  one FM and receipt number with two fiscal signs                -> both quarantined
  FS01  a sugar line far above the other sugar lines                   -> accepted_with_limitations (enters analytics)
  FS02  a 50 kg sugar bag among 1–2 kg packs                           -> accepted_with_limitations (enters analytics)
  a refund covering a whole sale                                       -> the sale is reversed
A three-day promotion (a printed 10 % line discount on sunflower oil at one seller) gives promo = yes, and one
receipt carries a receipt-level discount so the effective unit price differs from the printed one.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import lru_cache
from uuid import NAMESPACE_URL, UUID, uuid5

import duckdb

from xray.contracts.fiscal import IntegritySignalOut, LineOut, StateChangeOut
from xray.contracts.results import AnalyticResult
from xray.core.schemas import DataContext, Provenance
from xray.core.timeutil import TASHKENT, utcnow
from xray.modules.fiscal import analytics, integrity, snapshot
from xray.modules.fiscal.canon import (
    PRICE_KIND,
    CanonLine,
    CanonReceipt,
    effective_unit_prices,
    money,
    normalize_unit,
)
from xray.modules.fiscal.mxik import DEMO_DATASET, DEMO_SOURCE
from xray.modules.fiscal.schemas import (
    DemoGeneratorOut,
    FiscalDemoOut,
    FiscalSourceOut,
    LineDetailOut,
    ReceiptDetailOut,
)
from xray.modules.fiscal.service import integrity_result
from xray.modules.sources.adapters.common import product_key
from xray.warehouse.contract import create_contract_tables

GENERATOR_VERSION = "1"
SEED = 20261201
PREFIX = "NAMUNA-"
PROVENANCE = Provenance.synthetic_evaluation
SNAPSHOT_ID = f"namuna-{DEMO_DATASET}-v{GENERATOR_VERSION}"
FIRST_DAY = date(2026, 11, 16)
DAYS = 14
DELIVERED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TASHKENT)
NAMESPACE = uuid5(NAMESPACE_URL, "xray/fiscal/demo")

LABEL_UZ = "Namuna ma’lumot: sintetik cheklar (haqiqiy emas)"
LIMITATION_UZ = (
    "Sintetik namuna: ish maydoni qanday ishlashini ko‘rsatadi, bozor haqida hech narsa demaydi. Kuzatilgan "
    "ma’lumot bilan aralashtirilmaydi va model provayderiga yuborilmaydi."
)
NOTE_UZ = (
    f"Generator {DEMO_DATASET} v{GENERATOR_VERSION}, urug‘ {SEED}. Rekvizitlar {PREFIX} bilan boshlanadi; QR havola, "
    "STIR va QQS yo‘q. Signallar, holatlar va narx qatori haqiqiy yaxlitlik dvigateli va tahlil xizmatlaridan."
)


@dataclass(frozen=True)
class _Seller:
    code: str
    seller_kind: str
    level: float  # the seller's price level against the base price
    branches: tuple[tuple[str, str], ...]  # (branch code, region id)


@dataclass(frozen=True)
class _Good:
    product_id: str  # registry good
    code: str  # placeholder MXIK code
    name: str
    unit: str
    pack: Decimal  # quantity on a usual line
    base: int  # so‘m per unit (kg or l) on the first day
    drift: float  # relative change per day


SELLERS = (
    _Seller("NAMUNA-S01", "legal_entity", 1.00, (("F01", "toshkent_shahri"), ("F02", "toshkent_shahri"))),
    _Seller("NAMUNA-S02", "legal_entity", 1.04, (("F01", "toshkent_shahri"),)),
    _Seller("NAMUNA-S03", "individual_entrepreneur", 0.97, (("F01", "samarqand"),)),
    _Seller("NAMUNA-S04", "legal_entity", 1.02, (("F01", "toshkent_viloyati"),)),
)
SUGAR, FLOUR, OIL, RICE = GOODS = (
    _Good("sugar", "000101", "NAMUNA Oq shakar 1 kg", "kg", Decimal(1), 14500, 0.0006),
    _Good("flour", "000102", "NAMUNA Un 1-nav 2 kg", "kg", Decimal(2), 6800, 0.0),
    _Good("sunflower_oil", "000103", "NAMUNA Kungaboqar yog‘i 1 l", "l", Decimal(1), 24000, 0.001),
    _Good("rice", "000104", "NAMUNA Guruch 1 kg", "kg", Decimal(1), 18000, -0.0004),
)
PROMO = (
    "NAMUNA-S02",
    OIL.product_id,
    (7, 8, 9),
)  # seller, good, day offsets with a printed 10 % line discount


@dataclass
class DemoReceipt:
    id: UUID
    seller: _Seller
    branch: str
    region_id: str
    canon: CanonReceipt
    line_ids: dict[int, UUID]


@dataclass
class _Branch:
    seller: _Seller
    code: str
    region_id: str
    fm: str
    seq: int = 0


class _Generator:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)  # noqa: S311 (seeded synthetic data, not security)
        self.branches = [
            _Branch(s, code, region, f"{PREFIX}FM-{i + 1:02d}")
            for i, (s, code, region) in enumerate((s, c, r) for s in SELLERS for c, r in s.branches)
        ]
        self.receipts: list[DemoReceipt] = []

    def branch(self, seller: str, code: str = "F01") -> _Branch:
        return next(b for b in self.branches if b.seller.code == seller and b.code == code)

    def price(self, seller: _Seller, good: _Good, day: int) -> int:
        """So‘m per unit, rounded to 10 so‘m as shelf prices are."""
        noise = self.rng.uniform(-0.012, 0.012)
        return int(round(good.base * seller.level * (1 + good.drift * day) * (1 + noise), -1))

    def add(
        self,
        b: _Branch,
        when: datetime,
        items: list[
            tuple[_Good, Decimal, int, str | None]
        ],  # good, quantity, unit price, printed name override
        *,
        kind: str = "sale",
        line_discounts: dict[int, Decimal] | None = None,
        receipt_discount: Decimal = Decimal(0),
        total_delta: Decimal = Decimal(0),
        number: str | None = None,
        sign: str | None = None,
        original: tuple[str, str, str] | None = None,
    ) -> DemoReceipt:
        if number is None:
            b.seq += 1
            number = f"{PREFIX}{b.seq:04d}"
            sign = f"{PREFIX}FB-{b.fm[-2:]}{b.seq:04d}"
        assert sign is not None
        lines = []
        for no, (good, qty, price, name) in enumerate(items, start=1):
            amount = money(Decimal(price) * qty)
            lines.append(
                CanonLine(
                    line_no=no,
                    product_name=name or good.name,
                    quantity=qty,
                    unit=good.unit,
                    line_amount=amount,
                    discount=(line_discounts or {}).get(no, Decimal(0)),
                    unit_price_given=Decimal(price),
                    classification_code=good.code,
                )
            )
        total = sum((x.line_amount for x in lines), Decimal(0)) + total_delta
        payable = total - sum((x.discount for x in lines), Decimal(0)) - receipt_discount
        card = self.rng.random() < 0.6
        canon = CanonReceipt(
            record_ref=str(len(self.receipts) + 1),
            fiscal_module_id=b.fm,
            receipt_number=number,
            fiscal_sign=sign,
            receipt_kind=kind,
            purchased_at=when,
            merchant_pseudonym=b.seller.code,
            seller_kind=b.seller.seller_kind,
            total_amount=total,
            discount_amount=receipt_discount,
            cash_amount=None if card else payable,
            card_amount=payable if card else None,
            branch_code=b.code,
            region_id=b.region_id,
            original=original,
            lines=lines,
        )
        rid = uuid5(NAMESPACE, f"{b.fm}|{number}|{sign}|{kind}")
        receipt = DemoReceipt(
            id=rid,
            seller=b.seller,
            branch=b.code,
            region_id=b.region_id,
            canon=canon,
            line_ids={x.line_no: uuid5(NAMESPACE, f"{rid}|{x.line_no}") for x in lines},
        )
        self.receipts.append(receipt)
        return receipt

    def at(self, day: int, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(FIRST_DAY + timedelta(days=day), time(hour, minute), tzinfo=TASHKENT)

    def regular(self) -> None:
        for day in range(DAYS):
            for b in self.branches:
                for _ in range(self.rng.choice((0, 1, 1, 2))):
                    goods = self.rng.sample(GOODS, self.rng.choice((1, 2, 2, 3)))
                    items: list[tuple[_Good, Decimal, int, str | None]] = []
                    discounts: dict[int, Decimal] = {}
                    for no, good in enumerate(goods, start=1):
                        qty = good.pack * (self.rng.choice((1, 1, 1, 2)) if good is SUGAR else 1)
                        price = self.price(b.seller, good, day)
                        items.append((good, qty, price, None))
                        if (b.seller.code, good.product_id) == PROMO[:2] and day in PROMO[2]:
                            discounts[no] = money(Decimal(price) * qty / 10)
                    when = self.at(day, self.rng.randint(9, 20), self.rng.randint(0, 59))
                    self.add(b, when, items, line_discounts=discounts)

    def planted(self) -> None:
        s01, s02, s03, s04 = SELLERS
        b = self.branch("NAMUNA-S04")
        self.add(b, self.at(3, 18, 5), [(SUGAR, Decimal(1), self.price(s04, SUGAR, 3), None),
                                        (FLOUR, Decimal(2), self.price(s04, FLOUR, 3), None)],
                 total_delta=Decimal(1000))  # fmt: skip  # FV04
        b = self.branch("NAMUNA-S03")
        self.add(
            b, DELIVERED_AT + timedelta(hours=2), [(RICE, Decimal(1), self.price(s03, RICE, 13), None)]
        )  # FV08
        b = self.branch("NAMUNA-S01")
        first = self.add(b, self.at(10, 12, 40), [(OIL, Decimal(1), self.price(s01, OIL, 10), None)])
        self.add(b, self.at(10, 12, 41), [(OIL, Decimal(1), self.price(s01, OIL, 10), None)],
                 number=first.canon.receipt_number, sign=f"{first.canon.fiscal_sign}9")  # fmt: skip  # FC02
        b = self.branch("NAMUNA-S02")
        self.add(b, self.at(12, 16, 20), [(SUGAR, Decimal(1), 45000, None)])  # FS01
        b = self.branch("NAMUNA-S03")
        self.add(
            b,
            self.at(6, 10, 15),
            [(SUGAR, Decimal(50), self.price(s03, SUGAR, 6), "NAMUNA Oq shakar 50 kg qop")],
        )  # FS02
        b = self.branch("NAMUNA-S01", "F02")
        sale = self.add(b, self.at(8, 11, 0), [(RICE, Decimal(1), self.price(s01, RICE, 8), None),
                                               (SUGAR, Decimal(1), self.price(s01, SUGAR, 8), None)])  # fmt: skip
        c = sale.canon
        self.add(b, self.at(8, 15, 30), [(RICE, Decimal(1), int(c.lines[0].unit_price), None),
                                         (SUGAR, Decimal(1), int(c.lines[1].unit_price), None)],
                 kind="refund", original=(c.fiscal_module_id, c.receipt_number, c.fiscal_sign))  # fmt: skip
        b = self.branch("NAMUNA-S04")
        self.add(b, self.at(11, 19, 30), [(OIL, Decimal(1), self.price(s04, OIL, 11), None),
                                          (RICE, Decimal(2), self.price(s04, RICE, 11), None)],
                 receipt_discount=Decimal(2000))  # fmt: skip


def generate(seed: int = SEED) -> list[DemoReceipt]:
    """The sample's receipts, in generation order."""
    g = _Generator(seed)
    g.regular()
    g.planted()
    return g.receipts


def _eval(r: DemoReceipt) -> integrity.EvalReceipt:
    c = r.canon
    return integrity.EvalReceipt(
        id=r.id,
        source_id=DEMO_SOURCE,
        fiscal_module_id=c.fiscal_module_id,
        receipt_number=c.receipt_number,
        fiscal_sign=c.fiscal_sign,
        receipt_kind=c.receipt_kind,
        purchased_at=c.purchased_at,
        received_at=DELIVERED_AT,
        merchant_id=uuid5(NAMESPACE, r.seller.code),
        total_amount=c.total_amount,
        discount_amount=c.discount_amount,
        payments={"cash_amount": c.cash_amount, "card_amount": c.card_amount, "other_amount": c.other_amount},
        original=c.original,
        lines=[
            integrity.EvalLine(
                id=r.line_ids[x.line_no],
                line_no=x.line_no,
                classification_code=x.classification_code,
                product_name=x.product_name,
                quantity=x.quantity,
                unit=x.unit,
                unit_price=x.unit_price,
                unit_price_given=x.unit_price_given,
                line_amount=x.line_amount,
                discount=x.discount,
                vat_rate=None,
                vat_amount=None,
            )
            for x in c.lines
        ],
    )


def _product_key(line: CanonLine) -> str | None:
    norm = normalize_unit(line.unit)
    good = next((g for g in GOODS if g.code == line.classification_code), None)
    if norm is None or good is None:
        return None
    return product_key(good.product_id, f"{DEMO_DATASET} mxik:{good.code}", norm[0])


def _detail(r: DemoReceipt, state: str, reason: str, signals: list[integrity.Signal]) -> ReceiptDetailOut:
    c = r.canon
    effective = effective_unit_prices(c)
    keys = {x.line_no: _product_key(x) for x in c.lines}
    return ReceiptDetailOut(
        id=str(r.id),
        purchased_at=c.purchased_at,
        merchant=r.seller.code,
        branch=r.branch,
        region_id=r.region_id,
        receipt_kind=c.receipt_kind,
        total_amount=c.total_amount,
        reliability_state=state,  # type: ignore[arg-type]
        verification_status="not_available",
        signal_count=len(signals),
        claim_count=0,
        observation_count=1,
        fiscal_sign=c.fiscal_sign,
        terminal_id=c.fiscal_module_id,
        receipt_number=c.receipt_number,
        discount_amount=c.discount_amount,
        vat_amount=None,
        lines=[
            LineOut(
                line_no=x.line_no,
                classification_code=x.classification_code,
                gtin=None,
                product_name=x.product_name,
                product_key=keys[x.line_no],
                quantity=x.quantity,
                unit=x.unit,
                unit_price=x.unit_price,
                line_total=x.line_amount,
                discount=x.discount,
            )
            for x in c.lines
        ],
        claims=[],
        corrections=[],
        refunds=[],
        verifications=[],
        signals=[
            IntegritySignalOut(
                rule_id=s.rule_id,
                signal_class=integrity.RULES_BY_ID[s.rule_id].signal_class,  # type: ignore[arg-type]
                severity=integrity.RULES_BY_ID[s.rule_id].severity,  # type: ignore[arg-type]
                reason_code=s.reason_code,
                details=s.details,
                model_version=integrity.MODEL_VERSION,
                created_at=DELIVERED_AT,
                resolved_at=None,
            )
            for s in sorted(signals, key=lambda s: (s.rule_id, str(s.line_id)))
        ],
        history=[
            StateChangeOut(
                from_state=None,
                to_state=state,
                reason_code=reason,
                rationale=None,
                actor=None,
                at=DELIVERED_AT,
            )
        ],  # fmt: skip
        provenance=PROVENANCE.value,
        source_id=DEMO_SOURCE,
        dataset_id=DEMO_DATASET,
        seller_kind=r.seller.seller_kind,
        receipt_link=None,
        payments={"cash_amount": c.cash_amount, "card_amount": c.card_amount, "other_amount": c.other_amount},
        line_details=[
            LineDetailOut(
                line_no=x.line_no,
                classification_code=x.classification_code,
                gtin=None,
                product_name=x.product_name,
                product_key=keys[x.line_no],
                product_id=(keys[x.line_no] or "").split("~", 1)[0] or None,
                quantity=x.quantity,
                unit=x.unit,
                unit_price=x.unit_price,
                effective_unit_price=effective.get(x.line_no, x.unit_price),
                line_total=x.line_amount,
                discount=x.discount,
                vat_rate=None,
                committent=None,
            )
            for x in c.lines
        ],
    )


def _context(start: date, end: date) -> DataContext:
    return DataContext(
        dataset_id=DEMO_DATASET,
        dataset_label=LABEL_UZ,
        provenance=PROVENANCE,
        snapshot_id=SNAPSHOT_ID,
        coverage_start=start,
        coverage_end=end,
        as_of=utcnow(),
        notes=[NOTE_UZ, LIMITATION_UZ],
    )


def _snapshot_inputs(
    receipts: list[DemoReceipt], states: dict[UUID, tuple[str, bool]]
) -> snapshot.FiscalInputs:
    blob = json.dumps([r.canon.canonical() for r in receipts], sort_keys=True, ensure_ascii=False).encode(
        "utf-8"
    )
    file_id = f"{SNAPSHOT_ID}-generator"
    lines = []
    for r in receipts:
        c = r.canon
        if c.receipt_kind != PRICE_KIND:
            continue
        state, eligible = states[r.id]
        for x in c.lines:
            lines.append(
                snapshot.FiscalLine(
                    source_id=DEMO_SOURCE,
                    provenance=PROVENANCE.value,
                    receipt_id=str(r.id),
                    line_id=str(r.line_ids[x.line_no]),
                    line_no=x.line_no,
                    purchased_at=c.purchased_at,
                    merchant=r.seller.code,
                    branch_code=r.branch,
                    region_id=r.region_id,
                    district=None,
                    product_key=_product_key(x),
                    classification_code=x.classification_code,
                    product_name=x.product_name,
                    quantity=x.quantity,
                    unit=x.unit,
                    unit_price=x.unit_price,
                    line_total=x.line_amount,
                    promo=snapshot.promo_state(x.discount, c.discount_amount),
                    reliability_state=state,
                    eligible=eligible,
                    file_id=file_id,
                    record_ref=int(c.record_ref),
                )
            )
    return snapshot.FiscalInputs(
        files=[
            snapshot.FiscalFile(
                file_id=file_id,
                source_id=DEMO_SOURCE,
                name=f"{PREFIX}generator {DEMO_DATASET} v{GENERATOR_VERSION} (urug‘ {SEED})",
                sha256=hashlib.sha256(blob).hexdigest(),
                bytes=len(blob),
                rows=len(receipts),
                columns=[],
                origin_ref=None,
            )
        ],
        lines=lines,
        receipts={DEMO_SOURCE: len({x.receipt_id for x in lines})},
        provenance={DEMO_SOURCE: PROVENANCE.value},
    )


def _analytics(inputs: snapshot.FiscalInputs) -> tuple[AnalyticResult, AnalyticResult, AnalyticResult]:
    con = duckdb.connect(":memory:")
    try:
        create_contract_tables(con)
        snapshot.write(con, inputs, {DEMO_SOURCE: DEMO_DATASET})
        return (
            analytics.series(con, SNAPSHOT_ID, DEMO_DATASET),
            analytics.sampling(con, SNAPSHOT_ID, DEMO_DATASET),
            analytics.impact(con, SNAPSHOT_ID, DEMO_DATASET),
        )
    finally:
        con.close()


@lru_cache(maxsize=1)
def bundle() -> FiscalDemoOut:
    """The whole sample as /cheklar shows it: the path summary, every receipt with its detail, the integrity summary
    and the price band's results. Built once per process (the sample is deterministic)."""
    receipts = generate()
    evals = [_eval(r) for r in receipts]
    signals = integrity.evaluate(evals)  # also links refunds and corrections onto the originals
    by_receipt: dict[UUID, list[integrity.Signal]] = defaultdict(list)
    for s in signals:
        by_receipt[s.receipt_id].append(s)
    states: dict[UUID, tuple[str, bool]] = {}
    details = []
    for r, e in zip(receipts, evals, strict=True):
        state, reason = integrity.state_for(e, by_receipt[r.id], None)
        states[r.id] = (state, integrity.eligible(state, e.receipt_kind))
        details.append(_detail(r, state, reason, by_receipt[r.id]))
    details.sort(key=lambda d: (d.purchased_at, d.id), reverse=True)  # newest first, as the ledger lists

    days = [r.canon.purchased_at.astimezone(TASHKENT).date() for r in receipts]
    state_lines: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in receipts:
        state_lines[states[r.id][0]][0] += 1
        state_lines[states[r.id][0]][1] += len(r.canon.lines)
    rule_receipts: dict[str, set[UUID]] = defaultdict(set)
    rule_signals: Counter[str] = Counter()
    for s in signals:
        rule_receipts[s.rule_id].add(s.receipt_id)
        rule_signals[s.rule_id] += 1
    integrity_out = integrity_result(
        context=_context(min(days), max(days)),
        params={"source_id": DEMO_SOURCE},
        state_counts={k: (v[0], v[1]) for k, v in state_lines.items()},
        rule_counts={k: (len(rule_receipts[k]), rule_signals[k]) for k in rule_signals},
        kinds=dict(Counter(r.canon.receipt_kind for r in receipts)),
        eligible_receipts=sum(1 for _, ok in states.values() if ok),
        limitation=LIMITATION_UZ,
    )
    series, sampling, impact = _analytics(_snapshot_inputs(receipts, states))
    by_state = Counter(state for state, _ in states.values())
    purchased = [r.canon.purchased_at for r in receipts]
    return FiscalDemoOut(
        generator=DemoGeneratorOut(
            generator_id=DEMO_DATASET,
            version=GENERATOR_VERSION,
            seed=SEED,
            identifier_prefix=PREFIX,
            note_uz=NOTE_UZ,
        ),
        source=FiscalSourceOut(
            source_id=DEMO_SOURCE,
            path="demo",
            dataset_id=DEMO_DATASET,
            provenance=PROVENANCE,
            integration_state="synthetic_demo",
            integration_note=NOTE_UZ,
            label_uz=LABEL_UZ,
            limitation_uz=LIMITATION_UZ,
            receipts=len(receipts),
            lines=sum(len(r.canon.lines) for r in receipts),
            merchants=len({r.seller.code for r in receipts}),
            by_state=dict(sorted(by_state.items())),
            eligible_receipts=sum(1 for _, ok in states.values() if ok),
            first_purchase_at=min(purchased),
            last_purchase_at=max(purchased),
            last_received_at=DELIVERED_AT,
        ),
        receipts=details,
        integrity=integrity_out,
        series=series,
        sampling=sampling,
        impact=impact,
    )
