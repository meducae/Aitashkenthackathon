"""Entry questions for the empty workspace, derived from what the current snapshot actually holds.

Each suggestion names a dataset and product that exist, with their coverage period; a question whose data is not
available lists the missing prerequisite in `requires` instead of being offered as answerable."""

from __future__ import annotations

from typing import Any

from xray.contracts.analyst import SessionState, Suggestion
from xray.core.schemas import DATA_CLASS_LABELS_UZ

FISCAL_REQUIREMENT = "Soliq fiskal cheklari: ruxsat etilgan integratsiya hali yo‘q (awaiting_authorization)"


def _catalog() -> list[Any]:
    from xray.modules.observations import service as observations
    from xray.warehouse.access import current_snapshot, open_snapshot

    snapshot_id, path = current_snapshot()
    if not snapshot_id or not path:
        return []
    cursor = open_snapshot(snapshot_id, path)
    try:
        return list(observations.datasets(cursor))
    finally:
        cursor.close()


def _period(item: Any) -> str:
    if item.coverage_start and item.coverage_end:
        return f"{item.coverage_start.isoformat()} – {item.coverage_end.isoformat()}"
    return ""


def suggestions(permissions: frozenset[str], catalog: list[Any] | None = None) -> list[Suggestion]:
    try:
        items = _catalog() if catalog is None else catalog
    except Exception:  # noqa: BLE001 - no snapshot: only the prerequisite notes remain
        items = []
    out: list[Suggestion] = []
    exchange = [d for d in items if d.data_class.value == "observed_public" and d.market_type == "exchange"]
    retail = [d for d in items if d.data_class.value == "aggregated_observations"]
    synthetic = [d for d in items if d.data_class.value == "synthetic_evaluation"]

    for d in exchange[:2]:
        product = d.product_keys[0]
        out.append(
            Suggestion(
                label="Bozor narxlari dinamikasini tahlil qilish",
                question=(
                    f"{product.label}: {d.label} bo‘yicha {_period(d)} davrdagi minimal va maksimal narxlar qanday "
                    "o‘zgardi? Eng katta o‘zgarishlar qaysi korxonalarda bo‘ldi?"
                ),
                state=SessionState(
                    dataset_id=d.dataset_id,
                    product_keys=[product.product_key],
                    market_type="exchange_wholesale",
                ),
            )
        )
        if "signals.read" in permissions:
            out.append(
                Suggestion(
                    label="Noodatiy narx o‘zgarishlarini aniqlash",
                    question=(
                        f"{product.label} ({d.label}) bo‘yicha narx o‘sish epizodlari va kuzatuv signallarini ko‘rsating; "
                        "qaysilari tahlilchi tekshiruvini talab qiladi?"
                    ),
                    state=SessionState(
                        dataset_id=d.dataset_id,
                        product_keys=[product.product_key],
                        market_type="exchange_wholesale",
                    ),
                )
            )
    for d in retail[:2]:
        product = d.product_keys[0]
        out.append(
            Suggestion(
                label="Mahsulotlar narxini hududlar bo‘yicha solishtirish"
                if d.geography == "district"
                else "Chakana o‘rtacha narxlar dinamikasi",
                question=(
                    f"{d.label}: {product.label} narxi {_period(d)} davrda qanday o‘zgardi? "
                    f"Ma’lumot sinfi: {DATA_CLASS_LABELS_UZ[d.data_class.value]}."
                ),
                state=SessionState(
                    dataset_id=d.dataset_id, product_keys=[product.product_key], market_type="retail"
                ),
            )
        )
    if synthetic and "signals.read" in permissions:
        d = synthetic[0]
        out.append(
            Suggestion(
                label="Sotuvchilarning parallel harakatlarini tekshirish (sintetik baholash)",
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
