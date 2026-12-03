"""The scope of surveillance counts, the event queue and the movers ranking (directive 12 §5 item 1).

`all` is every daily series of the dataset: on uzex_monitoring, every exchange contract in the open window.
`social_basket` keeps the products of registry B, the socially important products of VMQ-716 annex 1
(obs.monitored_products registry_id 'essential_goods'). Membership is the one the matrix's «Reyestr» filter and
GET /surveillance/datasets use (data.load_products), so a product is in or out of scope the same way on every
screen. A product filter (product_id family, product keys) narrows either scope.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from xray.contracts.surveillance import SurveillanceScope
from xray.modules.surveillance import data

ESSENTIAL = "essential_goods"
SCOPE_LABEL: dict[str, str] = {"all": "Barcha birja shartnomalari", "social_basket": "Ijtimoiy savat"}
SCOPE_BASIS: dict[str, str] = {
    "all": "To‘plamdagi barcha kunlik narx qatorlari: har bir shartnoma va narx turi alohida qator.",
    "social_basket": "VMQ-716 Nizomiga 1-ilova: ijtimoiy ahamiyatga ega mahsulotlar (B reyestri).",
}


@dataclass(frozen=True)
class Scoped:
    scope: SurveillanceScope
    label: str
    basis: str
    product_keys: tuple[str, ...] | None  # None: every product of the dataset
    product_labels: dict[str, str]  # product_key -> the dataset's label

    def allows(self, product_key: str | None) -> bool:
        return self.product_keys is None or (product_key is not None and product_key in self.product_keys)

    def product_count(self) -> int:
        """Products in scope that have daily series in this dataset."""
        if self.product_keys is None:
            return len(self.product_labels)
        return len(set(self.product_keys) & set(self.product_labels))


def in_family(product_key: str, product_id: str) -> bool:
    """A product id names its family: the key itself or any key «<product_id>~…» (the catalogue's spec suffix)."""
    return product_key == product_id or product_key.startswith(f"{product_id}~")


def resolve(
    con: Any,
    dataset_id: str,
    scope: SurveillanceScope,
    product_id: str | None = None,
    product_keys: tuple[str, ...] | list[str] = (),
) -> Scoped:
    products = data.load_products(con, dataset_id)
    labels = {key: label for key, label, _ in products}
    keys: set[str] | None = None
    if scope == "social_basket":
        keys = {key for key, _, registries in products if ESSENTIAL in registries}
    if product_id:
        family = {key for key in labels if in_family(key, product_id)}
        keys = family if keys is None else keys & family
    if product_keys:
        wanted = set(product_keys)
        keys = wanted if keys is None else keys & wanted
    return Scoped(
        scope=scope,
        label=SCOPE_LABEL[scope],
        basis=SCOPE_BASIS[scope],
        product_keys=None if keys is None else tuple(sorted(keys)),
        product_labels=labels,
    )


def stats(con: Any, dataset_id: str, scoped: Scoped) -> tuple[int, date | None]:
    """(daily series in scope, the latest observed day in scope)."""
    if scoped.product_keys == ():
        return 0, None
    sql = (
        "SELECT count(DISTINCT (entity_id, product_key, price_type, unit, market_type, contract_type, region_id,"
        " district)), max(obs_date) FROM obs.price_observations WHERE dataset_id = ? AND freq = 'day' AND eligible"
    )
    params: list[Any] = [dataset_id]
    if scoped.product_keys is not None:
        sql += " AND list_contains(?, product_key)"
        params.append(list(scoped.product_keys))
    row = con.execute(sql, params).fetchone()
    return (int(row[0]), row[1]) if row else (0, None)
