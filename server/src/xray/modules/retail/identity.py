"""Product identity engine (directive 09 §6.3): proposals, then the effective identity from reviewed links.

Proposals for one source product:
  EXACT_PRODUCT_MATCH    target gtin:<14 digits>, method gtin. Confirmed on creation when the GTIN is valid and no
                         other source product with the same GTIN states a different package (then it is proposed and
                         reviewed: a retailer may have reused or mistyped the barcode).
  COMPARABLE_UNIT_PRICE  target a catalogue product, method attribute_rules (one catalogue product named by its
                         terms, a readable package) or fuzzy_name (a similarity candidate). Always proposed: it enters
                         series only once an analyst confirms it (or another source product with the same GTIN has a
                         confirmed one, which its GTIN group inherits).
An ambiguous description, a missing package or no candidate gives no COMPARABLE proposal: the product stays
UNRESOLVED_MATCH, enters the review queue and stays out of every series. An analyst may then state the link.

CATEGORY_ALTERNATIVE and POTENTIAL_SUBSTITUTE relate catalogue-level identities (xray.modules.retail.substitution).
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from xray.modules.retail import names
from xray.modules.retail.gtin import Gtin
from xray.modules.retail.packs import Package


@dataclass(frozen=True)
class ProductFacts:
    id: str
    source_id: str
    retailer_id: str
    source_sku: str
    gtin: Gtin
    brand: str | None
    product_name: str
    package: Package

    @property
    def sku_identity(self) -> str:
        return f"sku:{self.source_id}:{self.retailer_id}:{self.source_sku}"


@dataclass(frozen=True)
class Proposal:
    relation: str
    target_kind: str
    target_id: str
    product_id: str | None
    norm_unit: str | None
    method: str
    score: float | None
    evidence: dict[str, Any]
    initial_status: str  # confirmed | proposed


@dataclass(frozen=True)
class Link:
    """A stored link with its status (the newest decision, else its initial status)."""

    id: str
    source_product_id: str
    relation: str
    target_id: str
    product_id: str | None
    norm_unit: str | None
    method: str
    status: str


@dataclass(frozen=True)
class Resolved:
    relation: str  # EXACT_PRODUCT_MATCH | COMPARABLE_UNIT_PRICE | UNRESOLVED_MATCH
    identity_id: str | None
    product_id: str | None
    norm_unit: str | None
    note_uz: str | None = None


def _package_evidence(p: Package) -> dict[str, Any]:
    return {
        "package_quantity": None if p.quantity is None else str(p.quantity),
        "package_unit": p.unit,
        "norm_unit": p.norm_unit,
        "package_origin": p.origin,
        **({"package_note": p.note} if p.note else {}),
    }


def propose(p: ProductFacts, same_gtin: Iterable[ProductFacts] = ()) -> list[Proposal]:
    """The proposals for a new source product. `same_gtin`: the other source products with the same valid GTIN."""
    out: list[Proposal] = []
    if p.gtin.status == "valid" and p.gtin.identity:
        conflicts = sorted(
            o.id for o in same_gtin
            if o.id != p.id and o.package.norm_quantity is not None and p.package.norm_quantity is not None
            and (o.package.norm_unit, o.package.norm_quantity) != (p.package.norm_unit, p.package.norm_quantity)
        )  # fmt: skip
        evidence: dict[str, Any] = {"gtin": p.gtin.gtin14, **_package_evidence(p.package)}
        if conflicts:
            evidence["package_conflict_with"] = conflicts
        out.append(Proposal("EXACT_PRODUCT_MATCH", "gtin", p.gtin.identity, None, p.package.norm_unit, "gtin", None,
                            evidence, "proposed" if conflicts else "confirmed"))  # fmt: skip
    if p.package.norm_unit is None:
        return out
    c = names.candidates(p.product_name, p.brand)
    if c.single:
        out.append(Proposal("COMPARABLE_UNIT_PRICE", "catalogue_product", c.single, c.single, p.package.norm_unit,
                            "attribute_rules", None, {"terms": list(c.matched), **_package_evidence(p.package)},
                            "proposed"))  # fmt: skip
    elif c.method == "fuzzy_name" and c.product_ids:
        pid = c.product_ids[0]
        out.append(Proposal("COMPARABLE_UNIT_PRICE", "catalogue_product", pid, pid, p.package.norm_unit,
                            "fuzzy_name", c.score, {"terms": list(c.matched), **_package_evidence(p.package)},
                            "proposed"))  # fmt: skip
    return out


def why_unresolved(p: ProductFacts) -> str:
    """The review queue's reason, in Uzbek."""
    if p.package.norm_unit is None:
        return f"Qadoq o‘qilmadi ({p.package.note or 'qadoq yo‘q'}): birlik narxi hisoblanmaydi."
    c = names.candidates(p.product_name, p.brand)
    if len(c.product_ids) > 1:
        return "Nom bir nechta katalog tovarini bildiradi: " + ", ".join(c.product_ids) + "."
    if c.method == "fuzzy_name":
        return f"Faqat o‘xshashlik nomzodi ({c.score}): tasdiqlash kerak."
    if c.method == "attribute_rules":
        return "Qoida nomzodi bor: tasdiqlash kerak."
    return "Katalogdagi hech bir tovar nomi topilmadi."


def resolve(products: Mapping[str, ProductFacts], links: Iterable[Link]) -> dict[str, Resolved]:
    """The effective identity of every source product from its links' current statuses."""
    exact: dict[str, str] = {}  # source product -> gtin identity (confirmed)
    comparable: dict[str, set[tuple[str, str]]] = defaultdict(
        set
    )  # source product -> {(product_id, norm_unit)}
    for link in links:
        if link.status != "confirmed":
            continue
        if link.relation == "EXACT_PRODUCT_MATCH":
            exact[link.source_product_id] = link.target_id
        elif link.relation == "COMPARABLE_UNIT_PRICE" and link.product_id and link.norm_unit:
            comparable[link.source_product_id].add((link.product_id, link.norm_unit))
    groups: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for sp_id, group in exact.items():
        groups[group] |= comparable.get(sp_id, set())
    out: dict[str, Resolved] = {}
    for sp_id, p in products.items():
        unit = p.package.norm_unit
        gid = exact.get(sp_id)
        own = {c for c in comparable.get(sp_id, set()) if c[1] == unit}
        inherited = {c for c in groups.get(gid, set()) if c[1] == unit} if gid else set()
        choices = own or inherited
        pids = {c[0] for c in choices}
        if unit is None:
            out[sp_id] = Resolved("UNRESOLVED_MATCH", gid, None, None, "qadoq o‘qilmadi")
        elif len(pids) > 1:
            out[sp_id] = Resolved("UNRESOLVED_MATCH", gid, None, unit,
                                  "bir nechta tasdiqlangan katalog tovari: " + ", ".join(sorted(pids)))  # fmt: skip
        elif pids:
            (pid,) = pids
            if gid:
                out[sp_id] = Resolved("EXACT_PRODUCT_MATCH", gid, pid, unit)
            else:
                out[sp_id] = Resolved("COMPARABLE_UNIT_PRICE", p.sku_identity, pid, unit)
        else:
            out[sp_id] = Resolved("UNRESOLVED_MATCH", gid, None, unit, "tasdiqlangan katalog tovari yo‘q")
    return out


# ------------------------------------------------------------------------------------------------------- precision
@dataclass(frozen=True)
class MethodPrecision:
    method: str
    reviewed: int
    confirmed: int
    rejected: int
    precision: float | None
    ci_low: float | None
    ci_high: float | None


def wilson(successes: int, n: int, z: float = 1.959964) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


@dataclass
class _Tally:
    confirmed: int = 0
    rejected: int = 0
    links: set[str] = field(default_factory=set)


def precision(decided: Iterable[tuple[str, str, str]]) -> list[MethodPrecision]:
    """Per method, over links that a person reviewed: (link_id, method, newest decision confirm | reject)."""
    tally: dict[str, _Tally] = defaultdict(_Tally)
    for link_id, method, decision in decided:
        t = tally[method]
        if link_id in t.links:
            continue
        t.links.add(link_id)
        if decision == "confirm":
            t.confirmed += 1
        else:
            t.rejected += 1
    out = []
    for method in ("gtin", "attribute_rules", "fuzzy_name"):
        t = tally.get(method, _Tally())
        n = t.confirmed + t.rejected
        ci = wilson(t.confirmed, n)
        out.append(MethodPrecision(method, n, t.confirmed, t.rejected, (t.confirmed / n) if n else None,
                                   ci[0] if ci else None, ci[1] if ci else None))  # fmt: skip
    return out
