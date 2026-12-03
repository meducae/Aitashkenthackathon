"""The comparison engine and the contract's guards: currency at the month, VAT alike or not at all, one data class,
demo on both sides or neither, and no verdict in any text."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from xray.contracts.intl import CONTEXT_NOTE_UZ, AdjustmentStep, BenchmarkComparison, verdict_free
from xray.core.schemas import Provenance
from xray.modules.intl import engine

OCT = date(2026, 10, 1)


def side(which: str, **kw: object) -> engine.SideInput:
    base = engine.SideInput(
        side=which,
        data_class=Provenance.aggregated_observations,
        demo=False,
        dataset_id="siat_3780" if which == "domestic" else "kz_stat_retail_monthly",
        dataset_label="test",
        country="UZ" if which == "domestic" else "KZ",
        geography_id="toshkent_shahri" if which == "domestic" else "kz-astana",
        geography_label="Toshkent shahri" if which == "domestic" else "Astana",
        geography_level="city",
        item_label="Shakar" if which == "domestic" else "Сахар-песок",
        price_type="average_market",
        market_type="retail",
        period=OCT,
        published_price=Decimal("14200000") if which == "domestic" else Decimal(439),
        published_unit="so‘m/t" if which == "domestic" else "в теңге за килограмм",
        currency="UZS" if which == "domestic" else "KZT",
        to_unit_factor=Decimal("0.001") if which == "domestic" else Decimal(1),
        unit_note="test",
        observations=1,
        vat_inclusion="not_stated",
    )
    return replace(base, **kw)  # type: ignore[arg-type]


FX = engine.FxInput("KZT", Decimal("24.16"), 31, date(2026, 10, 1), date(2026, 10, 31), "cbu_rates (kzt_uzs)")
VAT = {
    "UZ": engine.VatInput("UZ", Decimal(12), "verified", "Soliq kodeksi, 258-modda"),
    "KZ": engine.VatInput("KZ", None, "not_verified", "matn o‘qilmadi"),
}


def inputs(**kw: object) -> engine.ComparisonInputs:
    base = engine.ComparisonInputs(
        domestic=side("domestic"), foreign=side("foreign"), comparison_unit="kg", fx=FX, vat=VAT
    )
    for k, v in kw.items():
        setattr(base, k, v)
    return base


def step(c: BenchmarkComparison, kind: str, which: str = "both") -> AdjustmentStep:
    return next(s for s in c.steps if s.kind == kind and s.side == which)


def test_comparison_arithmetic_is_in_the_steps() -> None:
    c = engine.compute(inputs())
    assert step(c, "unit_normalization", "domestic").output_value == Decimal("14200.00")
    conversion = step(c, "currency_conversion", "foreign")
    assert (conversion.input_value, conversion.factor, conversion.output_value) == (
        Decimal("439.00"), Decimal("24.160000"), Decimal("10606.24"),
    )  # fmt: skip
    assert c.foreign_price_uzs == Decimal("10606.24")
    assert c.difference_uzs == Decimal("3593.76")
    assert c.difference_pct == 33.88
    assert c.eligible and c.reasons == []
    assert [s.order for s in c.steps] == list(range(1, len(c.steps) + 1))
    assert {s.kind for s in c.steps if s.status == "caveat"} == {"geography", "logistics", "quality"}
    assert c.context_note_uz == CONTEXT_NOTE_UZ


def test_without_the_months_rate_there_is_no_difference() -> None:
    c = engine.compute(inputs(fx=None))
    assert not c.eligible
    assert c.foreign_price_uzs is None and c.difference_uzs is None and c.difference_pct is None
    conversion = step(c, "currency_conversion", "foreign")
    assert conversion.status == "not_applied" and "10.2026" in (conversion.note_uz or "")
    assert not any(s.kind == "comparison" for s in c.steps)


def test_vat_is_not_removed_unless_both_sides_state_it_and_both_rates_are_verified() -> None:
    c = engine.compute(inputs())
    vat = step(c, "vat")
    assert vat.status == "not_applied"
    assert "stavka tasdiqlanmagan: Qozog‘iston" in (vat.note_uz or "")
    assert c.difference_uzs == Decimal("3593.76")  # prices as paid
    # Both sides state inclusion but one rate is not verified: still not applied.
    stated = inputs(
        domestic=side("domestic", vat_inclusion="stated_included"),
        foreign=side("foreign", vat_inclusion="stated_included"),
    )
    assert step(engine.compute(stated), "vat").status == "not_applied"


def test_vat_removed_on_both_sides_alike_when_stated_and_verified() -> None:
    vat = {**VAT, "KZ": engine.VatInput("KZ", Decimal(12), "verified", "test")}
    c = engine.compute(
        inputs(
            domestic=side("domestic", vat_inclusion="stated_included"),
            foreign=side("foreign", vat_inclusion="stated_included"),
            vat=vat,
        )
    )
    d, f = step(c, "vat", "domestic"), step(c, "vat", "foreign")
    assert d.status == f.status == "applied"
    assert d.output_value == Decimal("12678.57") and f.output_value == Decimal("9469.86")
    assert c.difference_pct == 33.88  # the same rate on both sides leaves the ratio as it was


def test_price_level_view_is_separate_and_states_its_years() -> None:
    ppp = {
        "UZ": engine.PppInput("UZ", 2025, 3573.2737, "wb"),
        "KZ": engine.PppInput("KZ", 2024, 190.877, "wb"),
    }
    c = engine.compute(inputs(ppp=ppp))
    level = step(c, "price_level")
    expected = round((14200 / 3573.2737) / (439 / 190.877), 4)
    assert c.price_level_ratio == expected and level.status == "applied"
    assert "O‘zbekiston 2025" in (level.note_uz or "") and "2024" in (level.note_uz or "")
    assert c.difference_pct == 33.88  # the market-rate comparison is unchanged
    assert step(engine.compute(inputs()), "price_level").status == "not_applied"


def test_one_data_class_and_demo_on_both_sides_or_neither() -> None:
    demo_foreign = side("foreign", data_class=Provenance.synthetic_evaluation, demo=True)
    with pytest.raises(ValidationError, match="data class"):
        engine.compute(inputs(foreign=demo_foreign))
    flagged_only = side("foreign", demo=True)
    with pytest.raises(ValidationError):
        engine.compute(inputs(foreign=flagged_only))
    both = inputs(
        domestic=side("domestic", data_class=Provenance.synthetic_evaluation, demo=True),
        foreign=demo_foreign,
    )
    c = engine.compute(both)
    assert c.demo and c.data_class == Provenance.synthetic_evaluation
    # Observed data never carries the synthetic class, and wholesale is never compared with retail.
    with pytest.raises(ValidationError):
        engine.compute(
            inputs(
                domestic=side("domestic", data_class=Provenance.synthetic_evaluation),
                foreign=side("foreign", data_class=Provenance.synthetic_evaluation),
            )
        )
    with pytest.raises(ValidationError):
        engine.compute(inputs(foreign=side("foreign", market_type="wholesale")))
    with pytest.raises(ValidationError):
        engine.compute(inputs(foreign=side("foreign", period=date(2026, 9, 1))))


@pytest.mark.parametrize(
    "text",
    [
        "Ichki narx ortiqcha",
        "Narx haddan tashqari yuqori",
        "Asossiz narx",
        "Цена завышена",
        "чрезмерная цена",
        "This price is excessive",
        "overpriced goods",
        "Kartel belgisi",
        "Монопольно высокая цена",
    ],
)
def test_verdict_terms_are_refused(text: str) -> None:
    with pytest.raises(ValueError, match="verdict"):
        verdict_free(text)
    with pytest.raises(ValidationError):
        AdjustmentStep(
            order=1, kind="comparison", side="both", status="applied", label_uz="Farq", note_uz=text
        )


def test_a_lower_foreign_price_is_stated_never_judged() -> None:
    c = engine.compute(inputs())
    texts = [c.context_note_uz, *c.limitations, *c.reasons]
    texts += [t for s in c.steps for t in (s.label_uz, s.note_uz) if t]
    assert all(verdict_free(t) == t for t in texts)
    assert step(c, "comparison").note_uz == "Ichki narx xorijiy narxdan 33,88% yuqori."
    assert verdict_free(CONTEXT_NOTE_UZ) == CONTEXT_NOTE_UZ


def test_comparison_id_is_reproducible() -> None:
    assert engine.compute(inputs()).comparison_id == engine.compute(inputs()).comparison_id
    other = inputs(foreign=side("foreign", published_price=Decimal(440)))
    assert engine.compute(other).comparison_id != engine.compute(inputs()).comparison_id


def test_the_table_alone_reproduces_every_figure() -> None:
    """Each step's output is its input × factor rounded to cents, and the difference comes from the shown figures."""
    vat = {**VAT, "KZ": engine.VatInput("KZ", Decimal(12), "verified", "test")}
    for c in (
        engine.compute(
            inputs(fx=engine.FxInput("KZT", Decimal("24.1612345"), 31, OCT, date(2026, 10, 31), "x"))
        ),
        engine.compute(
            inputs(
                domestic=side("domestic", vat_inclusion="stated_included"),
                foreign=side("foreign", vat_inclusion="stated_included"),
                vat=vat,
            )
        ),
    ):
        for s in c.steps:
            if s.status == "applied" and s.factor is not None and s.input_value is not None:
                assert s.output_value == (s.input_value * s.factor).quantize(Decimal("0.01")), s.kind
        last_domestic = [s for s in c.steps if s.side == "domestic" and s.output_value is not None][
            -1
        ].output_value
        assert c.foreign_price_uzs is not None and last_domestic is not None
        assert c.difference_uzs == last_domestic - c.foreign_price_uzs


def test_vat_note_names_a_missing_rate_as_a_reason() -> None:
    vat = {**VAT, "KZ": engine.VatInput("KZ", Decimal(12), "verified", "test")}
    c = engine.compute(
        inputs(
            domestic=side("domestic", vat_inclusion="stated_included"),
            foreign=side("foreign", vat_inclusion="stated_included"),
            vat=vat,
            fx=None,
        )
    )
    note = step(c, "vat").note_uz or ""
    assert "oy kursi yo‘q" in note and "Sabab: ." not in note


def test_quality_flags_for_extreme_deviation_and_pack_units() -> None:
    far = engine.compute(inputs(domestic=side("domestic", published_price=Decimal("30000000"))))
    assert [f.code for f in far.quality_flags] == ["extreme_deviation"]
    eggs = engine.compute(
        inputs(
            foreign=side(
                "foreign",
                published_price=Decimal(700),
                published_unit="десяток",
                to_unit_factor=Decimal("0.1"),
            ),
            domestic=side(
                "domestic",
                published_price=Decimal(1500),
                to_unit_factor=Decimal(1),
                published_unit="so‘m/dona",
            ),
            comparison_unit="pcs",
        )
    )
    assert [f.code for f in eggs.quality_flags] == ["stated_pack_unit"]
    assert "десяток" in eggs.quality_flags[0].message_uz
    assert engine.compute(inputs()).quality_flags == []
    demo = engine.compute(
        inputs(
            domestic=side(
                "domestic",
                data_class=Provenance.synthetic_evaluation,
                demo=True,
                published_price=Decimal("30000000"),
            ),
            foreign=side("foreign", data_class=Provenance.synthetic_evaluation, demo=True),
        )
    )
    assert demo.quality_flags == []
