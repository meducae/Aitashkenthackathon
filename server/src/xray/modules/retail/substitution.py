"""Product substitution relationships (directive 09 §6.6): similarity, stated, never established substitution.

CATEGORY_ALTERNATIVE  two resolved identities of the same catalogue product and normalized unit (other brands and
                      packs of sugar per kg): comparable alternatives on the shelf. Derived, not reviewed.
POTENTIAL_SUBSTITUTE  two catalogue products a shopper may use for the same purpose, from the curated pairs below with
                      their basis. Their evidence (unit, price level, availability overlap, shared regions) is computed
                      from observations at query time.
No pair is an empirically established substitution (`empirical` is always false): no cross-price elasticity is
estimated, and none is derived from text. The Market Digital Twin receives the pairs with an assumption grid of
cross-price elasticities (ASSUMED_FOR_SIMULATION) for sensitivity analysis, stated as assumptions.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

# (product a, product b, normalized unit, intended use) — curated, reviewed with this module.
CURATED: tuple[tuple[str, str, str, str], ...] = (
    ("sunflower_oil", "cottonseed_oil", "l", "O‘simlik yog‘i: ovqat tayyorlash"),
    ("beef", "mutton", "t", "Qizil go‘sht: asosiy taom"),
    ("milk_fresh", "milk_packaged", "l", "Ichimlik suti"),
    ("apples", "pears", "t", "Meva"),
)
# Cross-price elasticity values for sensitivity runs: assumptions, not estimates (decision 42 state
# ASSUMED_FOR_SIMULATION).
ELASTICITY_GRID: tuple[float, ...] = (0.0, 0.25, 0.5, 1.0, 2.0)


@dataclass(frozen=True)
class Pair:
    relation: str
    a_id: str
    b_id: str
    product_id_a: str
    product_id_b: str
    norm_unit: str
    basis_uz: str
    empirical: bool = False


def alternatives(identities: Iterable[tuple[str, str, str]]) -> list[Pair]:
    """CATEGORY_ALTERNATIVE pairs from (identity id, product_id, norm unit) of resolved source products."""
    groups: dict[tuple[str, str], set[str]] = defaultdict(set)
    for identity, pid, unit in identities:
        groups[(pid, unit)].add(identity)
    out = []
    for (pid, unit), ids in sorted(groups.items()):
        ordered = sorted(ids)
        for i, a in enumerate(ordered):
            for b in ordered[i + 1 :]:
                out.append(Pair("CATEGORY_ALTERNATIVE", a, b, pid, pid, unit,
                                "Bir katalog tovari va o‘lchov birligi, boshqa aniq mahsulot (brend yoki qadoq)"))  # fmt: skip
    return out


def substitutes(present: Iterable[tuple[str, str]]) -> list[Pair]:
    """The curated POTENTIAL_SUBSTITUTE pairs whose two products are both present as (product_id, norm unit)."""
    have = set(present)
    return [
        Pair("POTENTIAL_SUBSTITUTE", a, b, a, b, unit, f"{use} (tanlangan juftlik; iste’molchi almashtirishi "
             "ma’lumotda isbotlanmagan)")
        for a, b, unit, use in CURATED
        if (a, unit) in have and (b, unit) in have
    ]  # fmt: skip
