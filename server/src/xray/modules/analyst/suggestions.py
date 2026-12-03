"""Entry questions for the empty workspace, derived from what the current snapshot actually holds.

A suggestion is offered as answerable (`requires == []`) only when the snapshot can answer it as asked:
  * it names a dataset and the product of that dataset with the most eligible observations of the dataset's primary
    price type, and that product has at least MIN_PERIODS observed periods in the snapshot;
  * it asks about that price type in the dataset's own words (a quote is never asked about as a min/max range);
  * it asks about enterprises or sellers only when the dataset is seller-level;
  * it carries the product's own observed period.
A question whose data is not available lists the missing prerequisite in `requires` instead.

README decision 53: a demo dataset is offered for a question only when no real dataset answers it, flagged `demo` so
the screen shows its "Namuna maʼlumot" badge."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Any

from xray.contracts.analyst import SessionState, Suggestion
from xray.contracts.observations import RANGE_PAIR
from xray.core.schemas import DATA_CLASS_LABELS_UZ

log = logging.getLogger("xray.analyst.suggestions")

FISCAL_REQUIREMENT = "Soliq fiskal cheklari: ruxsat etilgan integratsiya hali yo‘q (awaiting_authorization)"
MIN_PERIODS = 2
_CYRILLIC = re.compile(r"[Ѐ-ӿ]")


@dataclass(frozen=True)
class Coverage:
    """Eligible observations of one product and price type in the snapshot."""

    observations: int
    periods: int
    start: date
    end: date


CoverageMap = dict[tuple[str, str, str], Coverage]  # (dataset_id, product_key, price_type)


def snapshot_coverage(cursor: Any) -> CoverageMap:
    """Eligible observations per (dataset, product, price type) as the catalogue names price types: a min/max pair is
    one type, RANGE_PAIR, counted on its range_min rows (as observations.service does for the primary type)."""
    rows = cursor.execute(
        f"""
        SELECT dataset_id, product_key, CASE WHEN price_type = 'range_min' THEN '{RANGE_PAIR}' ELSE price_type END,
               count(*), count(DISTINCT obs_date), min(obs_date), max(obs_date)
        FROM obs.price_observations
        WHERE eligible AND price_type <> 'range_max'
        GROUP BY 1, 2, 3
        """
    ).fetchall()
    return {(r[0], r[1], r[2]): Coverage(int(r[3]), int(r[4]), r[5], r[6]) for r in rows}


def demo_datasets(cursor: Any) -> frozenset[str]:
    """README decision 53: the snapshot's demo datasets (none in a snapshot built before meta.dataset_demo)."""
    import duckdb

    try:
        return frozenset(
            str(r[0]) for r in cursor.execute("SELECT dataset_id FROM meta.dataset_demo").fetchall()
        )
    except duckdb.CatalogException:
        return frozenset()


Catalog = tuple[tuple[Any, ...], CoverageMap, frozenset[str]]


@lru_cache(maxsize=4)
def _snapshot_catalog(snapshot_id: str, path: str) -> Catalog:
    """The catalogue, coverage and demo datasets of one snapshot. A snapshot file never changes, so all are computed
    once."""
    from xray.modules.observations import service as observations
    from xray.warehouse.access import open_snapshot

    cursor = open_snapshot(snapshot_id, path)
    try:
        return tuple(observations.datasets(cursor)), snapshot_coverage(cursor), demo_datasets(cursor)
    finally:
        cursor.close()


def _catalog() -> Catalog:
    from xray.warehouse.access import current_snapshot

    snapshot_id, path = current_snapshot()
    if not snapshot_id or not path:
        return (), {}, frozenset()
    return _snapshot_catalog(snapshot_id, path)


def product_label(product: Any) -> str | None:
    """The product's Uzbek Latin label. The verbatim source text (`source_label`) is evidence, not a name, and never
    appears in a question. A snapshot built before labels had a basis (`label_basis` None) stored "family · source
    spec": its Cyrillic and repeated parts are left out, and a label with no Latin part gives None."""
    if getattr(product, "label_basis", None) is not None:
        return str(product.label).strip() or None
    latin = [p.strip() for p in str(product.label).split(" · ") if p.strip() and not _CYRILLIC.search(p)]
    # a part that another part already contains adds nothing ("Olma · Olma", "Dizel yoqilg‘isi · Dizel yoqilg‘isi EVRO")
    parts = [
        p for i, p in enumerate(latin)
        if not any(j != i and p.casefold() in q.casefold() and (len(q) > len(p) or j < i) for j, q in enumerate(latin))
    ]  # fmt: skip
    return " · ".join(parts) or None


def primary_price_type(dataset: Any) -> Any | None:
    types = list(dataset.price_types)
    return next((t for t in types if t.primary), types[0] if types else None)


def price_phrase(price_type: Any) -> str:
    """The price type in the dataset's own words, as the object of a question ("birja kotirovkasi (joriy narx)")."""
    label = str(price_type.label_uz).strip()
    if not label:
        return str(price_type.price_type)
    return label[:1].lower() + label[1:] if label[1:2].islower() else label  # "SIAT …" keeps its capitals


def best_product(dataset: Any, coverage: CoverageMap) -> tuple[Any, Any, Coverage] | None:
    """The dataset's product with the most observed periods (then observations) of its primary price type, among the
    products with at least MIN_PERIODS periods and a Latin name."""
    price_type = primary_price_type(dataset)
    if price_type is None:
        return None
    best: tuple[Any, Any, Coverage] | None = None
    for product in dataset.product_keys:
        cov = coverage.get((dataset.dataset_id, product.product_key, price_type.price_type))
        if cov is None or cov.periods < MIN_PERIODS or product_label(product) is None:
            continue
        if best is None or (cov.periods, cov.observations) > (best[2].periods, best[2].observations):
            best = (product, price_type, cov)
    return best


def _period(cov: Coverage) -> str:
    return f"{cov.start.isoformat()} – {cov.end.isoformat()}"


def _state(dataset: Any, product: Any, cov: Coverage, market_type: str) -> SessionState:
    return SessionState(
        dataset_id=dataset.dataset_id,
        product_keys=[product.product_key],
        market_type=market_type,  # type: ignore[arg-type]
        period_start=cov.start,
        period_end=cov.end,
    )


def suggestions(
    permissions: frozenset[str],
    catalog: Sequence[Any] | None = None,
    coverage: CoverageMap | None = None,
    demo: frozenset[str] = frozenset(),
) -> list[Suggestion]:
    items: Sequence[Any]
    try:
        items, counts, demo = _catalog() if catalog is None else (catalog, coverage or {}, demo)
    except Exception:  # noqa: BLE001 - the workspace still opens; only the prerequisite notes remain
        log.exception("analyst suggestions: snapshot catalogue unavailable")
        items, counts, demo = (), {}, frozenset()
    out: list[Suggestion] = []

    def answering(group: Sequence[Any]) -> list[Any]:
        return [d for d in group if best_product(d, counts) is not None]

    real = [d for d in items if d.dataset_id not in demo]
    demos = [d for d in items if d.dataset_id in demo]
    # Each question is asked of real data when any answers it, else of a demo dataset (decision 53).
    exchange = answering(
        [d for d in real if d.data_class.value == "observed_public" and d.market_type == "exchange"]
    ) or answering([d for d in demos if d.market_type in ("exchange", "wholesale")])
    retail = answering([d for d in real if d.data_class.value == "aggregated_observations"]) or answering(
        [d for d in demos if d.market_type == "retail"]
    )
    synthetic = answering(
        [d for d in real if d.data_class.value == "synthetic_evaluation" and d.entity_level == "seller"]
    ) or answering([d for d in demos if d.entity_level == "seller"])

    def labelled(label: str, d: Any) -> dict[str, Any]:
        return {"label": label, "demo": d.dataset_id in demo}

    offered = 0
    for d in exchange:
        found = best_product(d, counts)
        if found is None or offered == 2:
            continue
        offered += 1
        product, price_type, cov = found
        name = product_label(product) or product.product_key  # best_product keeps only named products
        question = (
            f"{name}: {d.label} bo‘yicha {_period(cov)} davrda {price_phrase(price_type)} qanday o‘zgardi?"
        )
        if d.entity_level == "seller":
            question += " Eng katta o‘zgarishlar qaysi korxonalarda bo‘ldi?"
        out.append(
            Suggestion(
                **labelled("Bozor narxlari dinamikasini tahlil qilish", d),
                question=question,
                state=_state(d, product, cov, "exchange_wholesale"),
            )
        )
        if "signals.read" in permissions and d.entity_level == "seller":
            out.append(
                Suggestion(
                    **labelled("Noodatiy narx o‘zgarishlarini aniqlash", d),
                    question=(
                        f"{name} ({d.label}) bo‘yicha narx o‘sish epizodlari va kuzatuv signallarini ko‘rsating; "
                        "qaysilari tahlilchi tekshiruvini talab qiladi?"
                    ),
                    state=_state(d, product, cov, "exchange_wholesale"),
                )
            )
    offered = 0
    for d in retail:
        found = best_product(d, counts)
        if found is None or offered == 2:
            continue
        offered += 1
        product, price_type, cov = found
        out.append(
            Suggestion(
                **labelled("Chakana o‘rtacha narxlar dinamikasi", d),
                question=(
                    f"{d.label}: {product_label(product) or product.product_key} {price_phrase(price_type)} {_period(cov)} davrda qanday "
                    f"o‘zgardi? Ma’lumot sinfi: {DATA_CLASS_LABELS_UZ[d.data_class.value]}."
                ),
                state=_state(d, product, cov, "retail"),
            )
        )
    # A cross-product question: offered when some product of the dataset has a series to compare.
    if synthetic and "signals.read" in permissions:
        d = synthetic[0]
        out.append(
            Suggestion(
                **labelled("Sotuvchilarning parallel harakatlarini tekshirish (sintetik baholash)", d),
                question=(
                    f"Sintetik baholash rejimida ({d.label}): qaysi mahsulotlarda sotuvchilar guruhining bir vaqtdagi "
                    "parallel narx harakatlari mustaqil nazorat guruhidan farq qiladi?"
                ),
                state=SessionState(dataset_id=d.dataset_id, market_type="exchange_wholesale"),
            )
        )
    out.append(
        Suggestion(
            label="Tranzaksiya ma’lumotlarining ishonchliligini tahlil qilish",
            question="Fiskal cheklar bo‘yicha takroriy va tuzatilgan cheklar ulushi qanday?",
            state=SessionState(market_type="fiscal_retail"),
            requires=[FISCAL_REQUIREMENT],
        )
    )
    return out
