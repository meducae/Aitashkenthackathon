"""The retail engines without a database: GTIN, packages, multilingual candidates, identity (Workflow C),
availability and promotion (Workflow D), substitution."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from xray.modules.retail import availability, gtin, identity, names, packs, promotion, substitution
from xray.modules.retail.identity import Link, ProductFacts

D0 = date(2026, 11, 2)


# --------------------------------------------------------------------------------------------------------- GTIN
@pytest.mark.parametrize(
    ("raw", "status"),
    [
        ("4006381333931", "valid"),
        ("5901234123457", "valid"),
        ("036000291452", "valid"),  # UPC-A
        ("9780201379624", "valid"),  # ISBN-13
        ("4006381333932", "invalid_check_digit"),
        ("4006 3813 3393 1", "valid"),
        (gtin.with_check_digit("200123456789"), "restricted_circulation"),  # in-store / variable measure
        (gtin.with_check_digit("021234567890"), "restricted_circulation"),
        (gtin.with_check_digit("981234567890"), "restricted_circulation"),  # coupon
        (gtin.with_check_digit("9" + "4006381333931"[:-1]), "restricted_circulation"),  # GTIN-14 indicator 9
        ("12345", "malformed"),
        ("abcdefghijklm", "malformed"),
        ("0000000000000", "malformed"),
        ("", "missing"),
        (None, "missing"),
    ],
)
def test_gtin_status(raw: str | None, status: str) -> None:
    assert gtin.parse(raw).status == status


def test_gtin_identity_is_the_14_digit_form_and_the_demo_prefix_is_gs1s() -> None:
    assert (
        gtin.parse("4006381333931").identity == gtin.parse("04006381333931").identity == "gtin:04006381333931"
    )
    demo = gtin.with_check_digit("952000000001")
    assert gtin.parse(demo).status == "valid" and demo.startswith(gtin.DEMO_PREFIX)


# ------------------------------------------------------------------------------------------------------ packages
@pytest.mark.parametrize(
    ("quantity", "unit", "name", "norm"),
    [
        (None, None, "Shakar 1 kg", ("t", Decimal("0.001"))),
        (None, None, "Мука в/с 2кг", ("t", Decimal("0.002"))),
        (None, None, "Масло подсолнечное 0,9 л", ("l", Decimal("0.9"))),
        (None, None, "Tuxum 10 dona", ("pcs", Decimal(10))),
        (None, None, "Sut 2x1 l", ("l", Decimal(2))),
        (None, None, "Guruch 900 g", ("t", Decimal("0.0009"))),
        ("1", "kg", "Shakar", ("t", Decimal("0.001"))),
        ("1", "kg", "Shakar 1 kg", ("t", Decimal("0.001"))),
        ("1", "kg", "Shakar 5 kg", None),  # the columns and the description disagree
        (None, None, "Shakar 1 kg (5 kg qop)", None),  # two readings
        (None, None, "Non", None),
        (None, None, "Lavash", None),  # "l" inside a word is not litres
    ],
)
def test_package_reading(
    quantity: str | None, unit: str | None, name: str, norm: tuple[str, Decimal] | None
) -> None:
    p = packs.read(quantity, unit, name)
    assert ((p.norm_unit, p.norm_quantity) if p.norm_unit else None) == norm, p


# ------------------------------------------------------------------------------------------------- names
@pytest.mark.parametrize(
    ("name", "brand", "pids", "method"),
    [
        ("Сахар песок 1 кг", None, ("sugar",), "attribute_rules"),
        ("Shakar 1 kg", None, ("sugar",), "attribute_rules"),
        ("Шакар 1 кг", None, ("sugar",), "attribute_rules"),
        ("Масло подсолнечное рафинированное 1 л", None, ("sunflower_oil",), "attribute_rules"),
        ("Kungaboqar yog‘i 1 l", None, ("sunflower_oil",), "attribute_rules"),
        ("Масло сливочное 82% 200 г", None, ("butter",), "attribute_rules"),
        ("Makfa un 2 kg", "Makfa", ("flour",), "attribute_rules"),
        ("Масло 1 л", None, ("butter", "cottonseed_oil", "sunflower_oil"), "attribute_rules"),  # ambiguous
        ("Shakarr 1 kg", None, ("sugar",), "fuzzy_name"),
        ("Pishiriq 'Lazzat' 300 g", None, (), "none"),
    ],
)
def test_catalogue_candidates(name: str, brand: str | None, pids: tuple[str, ...], method: str) -> None:
    c = names.candidates(name, brand)
    assert (c.product_ids, c.method) == (pids, method), c
    assert (c.single is not None) == (len(pids) == 1 and method == "attribute_rules")


def test_script_detection() -> None:
    assert [names.script_of(t) for t in ("Shakar", "Шакар", "Shakar Шакар", "123")] == [
        "latin", "cyrillic", "mixed", "none"
    ]  # fmt: skip


# --------------------------------------------------------------------------------------- identity (Workflow C)
def _facts(pid: str, retailer: str, sku: str, gtin_raw: str | None, name: str, brand: str | None = None,
           q: str | None = None, u: str | None = None) -> ProductFacts:  # fmt: skip
    return ProductFacts(
        pid, "retail_export", retailer, sku, gtin.parse(gtin_raw), brand, name, packs.read(q, u, name)
    )


G1 = "4006381333931"
G2 = gtin.with_check_digit("400638133394")


def _links(facts: dict[str, ProductFacts], confirm: set[tuple[str, str]] = frozenset()) -> list[Link]:  # type: ignore[assignment]
    out = []
    by_gtin: dict[str, list[ProductFacts]] = {}
    for f in facts.values():
        if f.gtin.gtin14:
            by_gtin.setdefault(f.gtin.gtin14, []).append(f)
    for f in facts.values():
        for i, prop in enumerate(identity.propose(f, by_gtin.get(f.gtin.gtin14 or "", []))):
            status = "confirmed" if (f.id, prop.relation) in confirm else prop.initial_status
            out.append(Link(f"{f.id}-{i}", f.id, prop.relation, prop.target_id, prop.product_id, prop.norm_unit,
                            prop.method, status))  # fmt: skip
    return out


def test_identical_products_match_across_retailers() -> None:
    facts = {
        "a": _facts("a", "R1", "100", G1, "Shakar oq 1 kg"),
        "b": _facts("b", "R2", "XZ-9", G1, "Сахар белый 1 кг"),
    }
    links = _links(facts)
    exact = [link for link in links if link.relation == "EXACT_PRODUCT_MATCH"]
    assert [(link.target_id, link.status) for link in exact] == [(f"gtin:0{G1}", "confirmed")] * 2
    # nothing is in a series until one catalogue link is confirmed; then the GTIN group inherits it
    assert {r.relation for r in identity.resolve(facts, links).values()} == {"UNRESOLVED_MATCH"}
    resolved = identity.resolve(facts, _links(facts, {("a", "COMPARABLE_UNIT_PRICE")}))
    assert (
        resolved["a"]
        == resolved["b"]
        == identity.Resolved("EXACT_PRODUCT_MATCH", f"gtin:0{G1}", "sugar", "t")
    )


def test_different_package_sizes_are_different_products() -> None:
    facts = {
        "one": _facts("one", "R1", "1", G1, "Makfa un 1 kg", "Makfa"),
        "two": _facts("two", "R1", "2", G2, "Makfa un 2 kg", "Makfa"),
    }
    resolved = identity.resolve(
        facts, _links(facts, {("one", "COMPARABLE_UNIT_PRICE"), ("two", "COMPARABLE_UNIT_PRICE")})
    )
    assert resolved["one"].identity_id != resolved["two"].identity_id
    assert (
        resolved["one"].product_id == resolved["two"].product_id == "flour"
    )  # comparable per kg, not identical


def test_a_reused_gtin_with_another_package_is_reviewed_not_matched() -> None:
    facts = {"a": _facts("a", "R1", "1", G1, "Shakar 1 kg"), "b": _facts("b", "R2", "2", G1, "Shakar 5 kg")}
    exact = [link for link in _links(facts) if link.relation == "EXACT_PRODUCT_MATCH"]
    assert {link.status for link in exact} == {"proposed"}


def test_missing_identifiers_give_controlled_ambiguity() -> None:
    facts = {
        "x": _facts("x", "R1", "7", None, "Масло 1 л"),  # ambiguous, no GTIN
        "y": _facts("y", "R1", "8", "12345", "Shakar"),  # malformed GTIN, no package
        "z": _facts("z", "R2", "9", None, "Shakar 1 kg"),  # a rule candidate only
    }
    links = _links(facts)
    assert [link.relation for link in links if link.source_product_id in ("x", "y")] == []
    assert [(link.method, link.status) for link in links if link.source_product_id == "z"] == [
        ("attribute_rules", "proposed")
    ]
    assert {r.relation for r in identity.resolve(facts, links).values()} == {"UNRESOLVED_MATCH"}
    assert "bir nechta" in identity.why_unresolved(facts["x"])
    assert "Qadoq" in identity.why_unresolved(facts["y"])
    one = identity.resolve(facts, _links(facts, {("z", "COMPARABLE_UNIT_PRICE")}))["z"]
    assert one == identity.Resolved("COMPARABLE_UNIT_PRICE", "sku:retail_export:R2:9", "sugar", "t")


def test_precision_counts_only_reviewed_links() -> None:
    rows = [("1", "attribute_rules", "confirm")] * 1 + [("2", "attribute_rules", "confirm"),
                                                       ("3", "attribute_rules", "reject"), ("4", "fuzzy_name", "reject")]  # fmt: skip
    by = {m.method: m for m in identity.precision(rows)}
    assert (by["attribute_rules"].reviewed, by["attribute_rules"].confirmed) == (3, 2)
    assert by["attribute_rules"].precision == pytest.approx(2 / 3)
    assert by["gtin"].precision is None and by["gtin"].ci_low is None
    lo, hi = identity.wilson(2, 3) or (0, 0)
    assert 0 < lo < 2 / 3 < hi < 1


# ----------------------------------------------------------------------------------- availability (Workflow D)
def test_a_failed_collection_is_never_a_stockout() -> None:
    runs = [
        availability.RunFacts("r1", "R1", D0, "complete", True),
        availability.RunFacts("r2", "R1", D0 + timedelta(1), "failed", False),
        availability.RunFacts("r3", "R1", D0 + timedelta(2), "partial", False),
        availability.RunFacts("r4", "R1", D0 + timedelta(3), "complete", True),
    ]
    stated = [availability.Stated("r1", "p", "e"), availability.Stated("r1", "q", "e"), availability.Stated("r3", "q", "e"),
              availability.Stated("r4", "q", "e")]  # fmt: skip
    derived = {
        (d.run_id, d.source_product_id): (d.status, d.basis) for d in availability.derive(runs, stated)
    }
    assert derived == {
        ("r2", "p"): ("COLLECTION_FAILED", "failed_run"),
        ("r2", "q"): ("COLLECTION_FAILED", "failed_run"),
        ("r3", "p"): ("UNKNOWN", "partial_listing"),
        ("r4", "p"): ("NOT_LISTED", "complete_listing"),
    }
    points = [availability.Point(D0, "AVAILABLE"), availability.Point(D0 + timedelta(1), "COLLECTION_FAILED"),
              availability.Point(D0 + timedelta(2), "AVAILABLE")]  # fmt: skip
    assert availability.transitions(points) == [] and availability.disappearances(points) == []
    gone = [*points, availability.Point(D0 + timedelta(3), "NOT_LISTED")]
    assert availability.disappearances(gone) == [D0 + timedelta(3)]
    changes = availability.assortment_changes(runs, stated)
    assert changes == [("R1", D0 + timedelta(3), frozenset(), frozenset({"p"}))]


def test_a_decline_before_an_increase_is_a_lead_and_failures_do_not_count() -> None:
    P = availability.Point  # noqa: N806
    points = [P(D0, "AVAILABLE", Decimal(10000)), P(D0 + timedelta(3), "LIMITED_AVAILABILITY", Decimal(10000)),
              P(D0 + timedelta(5), "COLLECTION_FAILED"), P(D0 + timedelta(7), "AVAILABLE", Decimal(11500))]  # fmt: skip
    (event,) = availability.declines_before_increases(points)
    assert event.increase_pct == Decimal("15.0") and event.decline_days == (D0 + timedelta(3),)
    assert event.gap_days == (D0 + timedelta(5),)
    only_failures = [P(D0, "AVAILABLE", Decimal(10000)), P(D0 + timedelta(5), "COLLECTION_FAILED"),
                     P(D0 + timedelta(7), "AVAILABLE", Decimal(11500))]  # fmt: skip
    assert availability.declines_before_increases(only_failures) == []


# -------------------------------------------------------------------------------------- promotion (Workflow D)
def _series(prices: list[tuple[int, int, int | None, bool]]) -> list[promotion.Point]:
    """(day offset, shelf price, stated regular price, on promotion)."""
    return [
        promotion.Point(D0 + timedelta(d), Decimal(s), None if r is None else Decimal(r), p)
        for d, s, r, p in prices
    ]


def test_a_promotion_ending_is_not_a_price_increase() -> None:
    pts = _series([(0, 10000, 10000, False), (1, 10000, 10000, False), (2, 8500, 10000, True), (3, 8500, 10000, True),
                   (4, 10000, 10000, False), (5, 10000, 10000, False), (6, 10000, 10000, False)])  # fmt: skip
    (ep,) = promotion.episodes(pts)
    assert (ep.after, ep.stated_discount_pct, ep.signals) == ("returned_to_regular", Decimal("15.0"), [])
    assert ep.reference_price == Decimal("10000.00") and ep.reference_days == 2
    assert promotion.regular_changes(pts) == []


def test_a_structural_increase_is_not_a_promotion_ending() -> None:
    plain = _series([(0, 10000, 10000, False), (1, 10000, 10000, False), (2, 11000, 11000, False),
                     (3, 11000, 11000, False), (4, 11000, 11000, False)])  # fmt: skip
    assert promotion.episodes(plain) == []
    (change,) = promotion.regular_changes(plain)
    assert (change.change_pct, change.persisted, change.after_promotion) == (Decimal("10.0"), True, False)
    masked = _series([(0, 10000, 10000, False), (1, 9000, 10000, True), (2, 9000, 10000, True),
                      (3, 11000, 11000, False), (4, 11000, 11000, False)])  # fmt: skip
    (ep,) = promotion.episodes(masked)
    assert ep.after == "structural_increase" and ep.after_price == Decimal(11000)
    (change,) = promotion.regular_changes(masked)
    assert change.after_promotion and change.persisted is False  # only one more regular day observed


def test_misleading_discount_patterns_are_review_signals() -> None:
    inflated = _series([(0, 10000, 10000, False), (1, 10000, 10000, False), (2, 9900, 13000, True),
                        (3, 10000, 10000, False), (4, 10000, 10000, False)])  # fmt: skip
    (ep,) = promotion.episodes(inflated)
    assert ep.stated_discount_pct == Decimal("23.8")
    assert set(ep.signals) == {"inflated_reference", "discount_not_below_reference"}
    permanent = _series([(d, 9000 if d % 3 else 10000, 10000, d % 3 != 0) for d in range(12)])
    assert "repeated_discount" in promotion.episodes(permanent)[-1].signals


def test_promotion_insufficient_and_ongoing() -> None:
    short = _series([(0, 10000, 10000, False), (1, 9000, 10000, True), (2, 10000, 10000, False)])
    assert promotion.episodes(short)[0].after == "insufficient_after"
    ongoing = _series([(0, 10000, 10000, False), (1, 9000, 10000, True)])
    assert promotion.episodes(ongoing)[0].after == "ongoing"


# ---------------------------------------------------------------------------------------------- substitution
def test_substitution_pairs_are_stated_never_empirical() -> None:
    alts = substitution.alternatives([("gtin:1", "sugar", "t"), ("gtin:2", "sugar", "t"), ("sku:x", "sugar", "l"),
                                      ("gtin:3", "flour", "t")])  # fmt: skip
    assert [(p.a_id, p.b_id) for p in alts] == [("gtin:1", "gtin:2")]
    subs = substitution.substitutes([("sunflower_oil", "l"), ("cottonseed_oil", "l"), ("beef", "t")])
    assert [(p.product_id_a, p.product_id_b, p.relation) for p in subs] == [
        ("sunflower_oil", "cottonseed_oil", "POTENTIAL_SUBSTITUTE")
    ]
    assert not any(p.empirical for p in alts + subs)
