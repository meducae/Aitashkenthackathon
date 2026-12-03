"""One benchmark comparison as a stepwise, reproducible adjustment table (contract: xray.contracts.intl).

Pure functions over typed inputs: the service reads the snapshot and hands the sides, the exchange rate, the VAT rates
and the PPP factors here. Every number in the output is derived from those inputs by the steps listed with it, so a
reader can redo the arithmetic from the table alone.

Rules (decision 48 and the lead's rulings on decision 53):
  * both sides have one data class (the validator of BenchmarkComparison enforces it);
  * units are converted only from the units the sources state;
  * the official exchange rate is the mean of the published daily rates inside the observation month;
  * VAT is removed only when both sources state that their prices include it and both rates are verified, so that
    both sides are treated alike; otherwise the comparison stays on prices as paid and the step says why;
  * the price-level view (PPP) is a separate figure, never a replacement for the market-rate comparison;
  * logistics and quality are caveats: no cost or quality data is stored, so nothing is adjusted for them;
  * no step or text calls a price excessive or names a cause.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from xray.contracts.intl import (
    COUNTRY_LABELS_UZ,
    EXTREME_DEVIATION_PCT,
    UNIT_LABELS_UZ,
    AdjustmentStep,
    BenchmarkComparison,
    MatchRef,
    PriceSide,
    QualityFlag,
)
from xray.core.schemas import Provenance

CENT = Decimal("0.01")
RATE = Decimal("0.000001")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_EVEN)


def rate(value: Decimal) -> Decimal:
    return value.quantize(RATE, rounding=ROUND_HALF_EVEN)


def fmt(value: Decimal | float, places: int = 2) -> str:
    """A number for Uzbek text: thin groups, decimal comma."""
    text = f"{Decimal(str(value)):,.{places}f}"
    return text.replace(",", " ").replace(".", ",")


@dataclass(frozen=True)
class SideInput:
    side: str  # domestic | foreign
    data_class: Provenance
    demo: bool
    dataset_id: str
    dataset_label: str
    country: str
    geography_id: str
    geography_label: str
    geography_level: str
    item_label: str
    price_type: str
    market_type: str
    period: date
    published_price: Decimal
    published_unit: str  # as the source states it
    currency: str
    to_unit_factor: Decimal  # price per comparison unit = published_price × to_unit_factor
    unit_note: str  # how the factor follows from the stated unit
    observations: int
    vat_inclusion: str
    product_key: str | None = None
    observation_ids: tuple[str, ...] = ()
    source_url: str | None = None
    source_file_id: str | None = None
    source_line: int | None = None

    @property
    def per_unit(self) -> Decimal:
        return self.published_price * self.to_unit_factor


@dataclass(frozen=True)
class FxInput:
    currency: str
    uzs_per_unit: Decimal  # mean of the daily rates inside the month
    rates: int
    first: date
    last: date
    source: str  # dataset and URL the rates come from
    demo: bool = False


@dataclass(frozen=True)
class VatInput:
    country: str
    rate: Decimal | None  # percent; None when not verified
    status: str  # verified | not_verified
    legal_reference: str
    source_url: str | None = None


@dataclass(frozen=True)
class PppInput:
    country: str
    year: int
    value: float  # local currency per international dollar
    source: str
    demo: bool = False


@dataclass
class ComparisonInputs:
    domestic: SideInput
    foreign: SideInput
    comparison_unit: str
    fx: FxInput | None
    vat: dict[str, VatInput] = field(default_factory=dict)  # by country (UZ and the foreign country)
    ppp: dict[str, PppInput] = field(default_factory=dict)  # by country
    match: MatchRef | None = None
    spec_notes: tuple[str, ...] = ()
    geography_note: str = ""
    limitations: tuple[str, ...] = ()


def comparison_id(inputs: ComparisonInputs) -> str:
    key = {
        "d": [inputs.domestic.dataset_id, inputs.domestic.product_key, inputs.domestic.geography_id,
              str(inputs.domestic.published_price), list(inputs.domestic.observation_ids)],
        "f": [inputs.foreign.dataset_id, inputs.foreign.item_label, inputs.foreign.geography_id,
              str(inputs.foreign.published_price), list(inputs.foreign.observation_ids)],
        "p": inputs.domestic.period.isoformat(),
        "u": inputs.comparison_unit,
        "x": [str(inputs.fx.uzs_per_unit), inputs.fx.rates] if inputs.fx else None,
        "m": inputs.match.match_id if inputs.match else None,
    }  # fmt: skip
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]


def _price_side(s: SideInput, comparison_unit: str) -> PriceSide:
    return PriceSide(
        side=s.side,  # type: ignore[arg-type]
        data_class=s.data_class,
        demo=s.demo,
        dataset_id=s.dataset_id,
        dataset_label=s.dataset_label,
        country=s.country,  # type: ignore[arg-type]
        geography_id=s.geography_id,
        geography_label=s.geography_label,
        geography_level=s.geography_level,  # type: ignore[arg-type]
        item_label=s.item_label,
        product_key=s.product_key,
        price_type=s.price_type,
        market_type=s.market_type,  # type: ignore[arg-type]
        period=s.period,
        freq="month",
        published_price=s.published_price,
        published_unit=s.published_unit,
        currency=s.currency,
        price_per_unit=money(s.per_unit),
        observations=s.observations,
        observation_ids=list(s.observation_ids[:50]),
        source_url=s.source_url,
        source_file_id=s.source_file_id,
        source_line=s.source_line,
        vat_inclusion=s.vat_inclusion,  # type: ignore[arg-type]
    )


def quality_flags(d: SideInput, f: SideInput, unit: str, pct: float | None) -> list[QualityFlag]:
    """What the data-quality review should check before the figure is shown prominently (directive 11 §20). Demo
    comparisons are generated, so nothing in them is sent for review."""
    if d.demo:
        return []
    unit_uz = UNIT_LABELS_UZ[unit]
    flags = []
    if pct is not None and abs(pct) > EXTREME_DEVIATION_PCT:
        flags.append(
            QualityFlag(
                code="extreme_deviation",
                message_uz=(
                    f"Farq {fmt(Decimal(str(pct)))}% (chegara ±{fmt(Decimal(str(EXTREME_DEVIATION_PCT)), 0)}%): "
                    "birlik, qadoq, spetsifikatsiya va valyuta tekshiruviga yuborilsin."
                ),
            )
        )
    if f.to_unit_factor != 1:
        flags.append(
            QualityFlag(
                code="stated_pack_unit",
                message_uz=(
                    f"Xorijiy narx «{f.published_unit}» uchun e’lon qilingan va 1 {unit_uz} ga "
                    f"× {fmt(f.to_unit_factor, 4)} bilan keltirilgan: qadoq hajmini tekshiring."
                ),
            )
        )
    return flags


def compute(inputs: ComparisonInputs) -> BenchmarkComparison:
    d, f, unit = inputs.domestic, inputs.foreign, inputs.comparison_unit
    unit_uz = UNIT_LABELS_UZ[unit]
    demo_suffix = " (namuna)" if d.demo else ""
    steps: list[AdjustmentStep] = []
    reasons: list[str] = []

    def add(**kw: object) -> None:
        steps.append(AdjustmentStep(order=len(steps) + 1, **kw))  # type: ignore[arg-type]

    # Foreign side: as published, then per comparison unit in its own currency.
    add(
        kind="source_price",
        side="foreign",
        status="applied",
        label_uz=f"{f.geography_label}: «{f.item_label}» manbadagi narx{demo_suffix}",
        output_value=f.published_price,
        unit=f"{f.currency} ({f.published_unit})",
        source=f.source_url,
        note_uz=f"{f.dataset_label}; {f.period:%m.%Y}.",
    )
    foreign_unit_price = money(f.per_unit)  # every later step starts from the figure the table shows
    add(
        kind="unit_normalization",
        side="foreign",
        status="applied",
        label_uz=f"1 {unit_uz} ga keltirish",
        input_value=f.published_price,
        factor=f.to_unit_factor,
        output_value=money(foreign_unit_price),
        unit=f"{f.currency}/{unit_uz}",
        note_uz=f.unit_note,
    )
    # Currency at the observation month.
    foreign_uzs: Decimal | None = None
    if inputs.fx is not None and inputs.fx.uzs_per_unit > 0:
        foreign_uzs = money(foreign_unit_price * rate(inputs.fx.uzs_per_unit))
        add(
            kind="currency_conversion",
            side="foreign",
            status="applied",
            label_uz=f"{f.currency} → so‘m: oy ichidagi rasmiy kurslar o‘rtachasi{demo_suffix}",
            input_value=money(foreign_unit_price),
            factor=rate(inputs.fx.uzs_per_unit),
            output_value=money(foreign_uzs),
            unit=f"so‘m/{unit_uz}",
            source=inputs.fx.source,
            note_uz=(
                f"{inputs.fx.rates} ta kunlik kurs, {inputs.fx.first:%d.%m.%Y}–{inputs.fx.last:%d.%m.%Y}; "
                f"1 {inputs.fx.currency} = {fmt(inputs.fx.uzs_per_unit, 4)} so‘m."
            ),
        )
    else:
        reasons.append(f"{f.currency}/UZS kursi {f.period:%m.%Y} uchun snapshotda yo‘q: so‘mga o‘tkazilmadi.")
        add(
            kind="currency_conversion",
            side="foreign",
            status="not_applied",
            label_uz=f"{f.currency} → so‘m",
            note_uz=reasons[-1],
        )
    # Domestic side: as published, then per comparison unit.
    add(
        kind="source_price",
        side="domestic",
        status="applied",
        label_uz=f"{d.geography_label}: «{d.item_label}» manbadagi narx{demo_suffix}",
        output_value=d.published_price,
        unit=f"so‘m ({d.published_unit})",
        source=d.source_url,
        note_uz=f"{d.dataset_label}; {d.period:%m.%Y}; {d.observations} ta kuzatuv.",
    )
    domestic_unit_price = money(d.per_unit)
    add(
        kind="unit_normalization",
        side="domestic",
        status="applied",
        label_uz=f"1 {unit_uz} ga keltirish",
        input_value=d.published_price,
        factor=d.to_unit_factor,
        output_value=money(domestic_unit_price),
        unit=f"so‘m/{unit_uz}",
        note_uz=d.unit_note,
    )
    # VAT: both sides alike or not at all.
    vd, vf = inputs.vat.get(d.country), inputs.vat.get(f.country)
    both_stated = d.vat_inclusion == "stated_included" and f.vat_inclusion == "stated_included"
    both_verified = bool(vd and vf and vd.rate is not None and vf.rate is not None)
    if both_stated and both_verified and foreign_uzs is not None:
        assert vd is not None and vf is not None and vd.rate is not None and vf.rate is not None
        fd = Decimal(1) / (Decimal(1) + vd.rate / 100)
        ff = Decimal(1) / (Decimal(1) + vf.rate / 100)
        add(
            kind="vat",
            side="domestic",
            status="applied",
            label_uz=f"QQSsiz narx: {fmt(vd.rate)}% chiqarildi",
            input_value=money(domestic_unit_price),
            factor=rate(fd),
            output_value=money(domestic_unit_price * rate(fd)),
            unit=f"so‘m/{unit_uz}",
            source=vd.source_url,
            note_uz=vd.legal_reference,
        )
        add(
            kind="vat",
            side="foreign",
            status="applied",
            label_uz=f"QQSsiz narx: {fmt(vf.rate)}% chiqarildi",
            input_value=money(foreign_uzs),
            factor=rate(ff),
            output_value=money(foreign_uzs * rate(ff)),
            unit=f"so‘m/{unit_uz}",
            source=vf.source_url,
            note_uz=vf.legal_reference,
        )
        domestic_unit_price = money(domestic_unit_price * rate(fd))
        foreign_uzs = money(foreign_uzs * rate(ff))
    else:
        why = []
        if foreign_uzs is None:
            why.append("xorijiy narx so‘mga o‘tkazilmadi (oy kursi yo‘q)")
        if not both_stated:
            why.append("manbalar narx QQSni o‘z ichiga olishini ikkala tomonda ham aytmaydi")
        if not both_verified:
            missing = [
                COUNTRY_LABELS_UZ.get(c, c)
                for c, v in ((d.country, vd), (f.country, vf))
                if v is None or v.rate is None
            ]
            why.append(f"stavka tasdiqlanmagan: {', '.join(missing)}")
        rates_text = "; ".join(
            f"{COUNTRY_LABELS_UZ.get(v.country, v.country)}: "
            + (f"{fmt(v.rate)}% ({v.legal_reference})" if v.rate is not None else "stavka tasdiqlanmagan")
            for v in (vd, vf) if v is not None
        )  # fmt: skip
        add(
            kind="vat",
            side="both",
            status="not_applied",
            label_uz="QQS chiqarilmadi: ikkala tomon iste’molchi to‘lagan narxda qoladi",
            note_uz=(
                "Sabab: " + " va ".join(why) + "." + (f" {rates_text}." if rates_text and not d.demo else "")
            ),
        )
    # The comparison itself.
    difference: Decimal | None = None
    pct: float | None = None
    if foreign_uzs is not None and foreign_uzs > 0:
        difference = domestic_unit_price - foreign_uzs
        pct = round(float(domestic_unit_price / foreign_uzs - 1) * 100, 2)
        direction = "yuqori" if difference > 0 else ("past" if difference < 0 else "teng")
        add(kind="comparison", side="both", status="applied",
            label_uz=f"Farq: ichki narx − xorijiy narx (so‘m/{unit_uz})",
            input_value=money(domestic_unit_price), output_value=money(difference), unit=f"so‘m/{unit_uz}",
            note_uz=(f"Ichki narx xorijiy narxdan {fmt(abs(Decimal(str(pct))))}% {direction}." if direction != "teng"
                     else "Ikki narx teng."))  # fmt: skip
    # Price-level view.
    level: float | None = None
    pd_, pf_ = inputs.ppp.get(d.country), inputs.ppp.get(f.country)
    if pd_ is not None and pf_ is not None and foreign_unit_price > 0:
        # Prices as paid in each currency: PPPs are built from purchasers' prices, so VAT is never removed here.
        level = round((float(d.per_unit) / pd_.value) / (float(foreign_unit_price) / pf_.value), 4)
        year_note = (
            f"yil {pd_.year}"
            if pd_.year == pf_.year
            else f"yillar: O‘zbekiston {pd_.year}, {f.country} {pf_.year}"
        )
        add(
            kind="price_level",
            side="both",
            status="applied",
            label_uz="Narx darajasi bo‘yicha nisbat (XTD/PPP): alohida ko‘rinish",
            output_value=Decimal(str(level)),
            unit="nisbat",
            source=pd_.source,
            note_uz=(
                f"(ichki narx ÷ {fmt(pd_.value, 4)}) ÷ (xorijiy narx {f.currency}da ÷ {fmt(pf_.value, 4)}); "
                f"{year_note}. 1 dan katta qiymat: mahsulotning umumiy narx darajasiga nisbatan narxi ichkarida "
                "xorijdagidan yuqori. Bozor kursidagi taqqoslashning o‘rnini bosmaydi."
            ),
        )
    else:
        add(
            kind="price_level",
            side="both",
            status="not_applied",
            label_uz="Narx darajasi bo‘yicha nisbat (XTD/PPP)",
            note_uz="Ikkala mamlakat uchun e’lon qilingan XTD (PPP) koeffitsienti snapshotda yo‘q.",
        )
    add(
        kind="geography",
        side="both",
        status="caveat",
        label_uz=f"{d.geography_label} ↔ {f.geography_label}",
        note_uz=inputs.geography_note or None,
    )
    add(
        kind="logistics",
        side="both",
        status="caveat",
        label_uz="Logistika xarajatlari hisobga olinmagan",
        note_uz="Tashish, saqlash va chegara xarajatlari bo‘yicha ma’lumot saqlanmagan: tuzatish qilinmadi.",
    )
    add(
        kind="quality",
        side="both",
        status="caveat",
        label_uz="Sifat va spetsifikatsiya farqlari",
        note_uz=" ".join(inputs.spec_notes)
        if inputs.spec_notes
        else "Moslashtirish asosida qayd etilgan farq yo‘q.",
    )
    return BenchmarkComparison(
        quality_flags=quality_flags(d, f, unit, pct),
        comparison_id=comparison_id(inputs),
        data_class=d.data_class,
        demo=d.demo,
        country=f.country,  # type: ignore[arg-type]
        country_label_uz=COUNTRY_LABELS_UZ.get(f.country, f.country),
        period=d.period,
        comparison_unit=unit,  # type: ignore[arg-type]
        domestic=_price_side(d, unit),
        foreign=_price_side(f, unit),
        foreign_price_uzs=money(foreign_uzs) if foreign_uzs is not None else None,
        difference_uzs=money(difference) if difference is not None else None,
        difference_pct=pct,
        price_level_ratio=level,
        eligible=not reasons,
        reasons=reasons,
        steps=steps,
        limitations=list(inputs.limitations),
        match=inputs.match,
    )
