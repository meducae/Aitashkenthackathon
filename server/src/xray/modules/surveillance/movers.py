"""The largest rises and falls on one comparable window (directive 12 §5 item 2, audit P1 «reyting talqini»).

Every ranked change spans the same two days: the dataset's last two days with observations (`from` the earlier,
`to` the later, its as_of). A series observed on only one of them is left out and counted, never compared over a
longer gap; with fewer than two such days the ranking is empty and the window says so. A change the price data guard
marks as a scale break (×max_ratio or more, a unit or contract mix-up) is left out and counted too, unless a reviewer
accepted that extreme (decision 69). Each row carries the seller, the contracts, the price type and the unit as the
source states it, so rows of different contracts or units are never read as one market move.
"""

from __future__ import annotations

from typing import Any

from xray.contracts.surveillance import MoverRow, MoversWindow, SurveillanceMovers
from xray.modules.surveillance import data, sources
from xray.modules.surveillance.detectors import price_type_label
from xray.modules.surveillance.engine import compute_changes
from xray.modules.surveillance.rules import RuleSet
from xray.modules.surveillance.scope import Scoped

BASIS = "oxirgi ikki kuzatilgan savdo kuni: har bir qator shu ikki kundagi narxlar bo‘yicha"
SMALLEST = 0.005  # a change that rounds to 0,00 % is neither a rise nor a fall (the ticker's flat rule)


def _last_two_days(con: Any, dataset_id: str, scoped: Scoped) -> list[Any]:
    sql = "SELECT DISTINCT obs_date FROM obs.price_observations WHERE dataset_id = ? AND freq = 'day' AND eligible"
    params: list[Any] = [dataset_id]
    if scoped.product_keys is not None:
        sql += " AND list_contains(?, product_key)"
        params.append(list(scoped.product_keys))
    return [r[0] for r in con.execute(sql + " ORDER BY obs_date DESC LIMIT 2", params).fetchall()]


def movers(
    con: Any, meta: data.DatasetMeta, rules: RuleSet, scoped: Scoped, limit: int
) -> SurveillanceMovers:
    days = _last_two_days(con, meta.dataset_id, scoped)

    def out(
        window: MoversWindow, counts: tuple[int, int, int], rises: list[MoverRow], falls: list[MoverRow]
    ) -> SurveillanceMovers:
        return SurveillanceMovers(
            dataset_id=meta.dataset_id,
            data_class=meta.provenance.value,
            as_of=days[0] if days else None,
            scope=scoped.scope,
            scope_label=scoped.label,
            scope_basis=scoped.basis,
            window=window,
            ranked=counts[0],
            left_out=counts[1],
            guarded=counts[2],
            rises=rises,
            falls=falls,
        )

    if len(days) < 2:  # no comparable window: stated, never computed
        return out(
            MoversWindow(from_date=None, to_date=days[0] if days else None, basis=BASIS), (0, 0, 0), [], []
        )
    to_day, from_day = days[0], days[1]
    if scoped.product_keys == ():
        series = []
    else:
        series = data.load_series(
            con,
            meta,
            data.SeriesFilter(product_keys=scoped.product_keys or (), date_from=from_day, date_to=to_day),
        )
    calendar = data.load_calendar(con, meta)
    rows: list[tuple[MoverRow, list[str]]] = []
    left_out = guarded = 0
    for s in series:
        points = [p for p in s.points if p.obs_date in (from_day, to_day)]
        if len(points) != 2:
            left_out += 1
            continue
        change = compute_changes(points, calendar, 0.0, rules.f("price_data_guard", "max_ratio"))[0]
        if change.kind == "scale_break":  # load_series marks an accepted extreme, which is then no break
            guarded += 1
            continue
        ids = [*points[0].observation_ids, *points[1].observation_ids]
        rows.append(
            (
                MoverRow(
                    series_key=s.key.key,
                    entity_id=s.key.entity_id,
                    entity_label=s.entity_label,
                    product_key=s.key.product_key,
                    product_label=scoped.product_labels.get(s.key.product_key, s.spec_label),
                    price_type=s.key.price_type,
                    price_type_label=price_type_label(s.key.price_type),
                    unit_label=s.price_unit_label,
                    contract_ids=[],
                    from_date=from_day,
                    to_date=to_day,
                    from_price=points[0].price,
                    to_price=points[1].price,
                    pct=round(change.pct, 4),
                ),
                ids,
            )
        )
    urls = sources.stored_urls(con, meta.dataset_id, (i for _, ids in rows for i in ids))
    ranked = [
        r.model_copy(
            update={
                "contract_ids": [
                    p.contract_id
                    for p in sources.pages_for((urls[i] for i in ids if i in urls), from_day, to_day)
                ]
            }
        )
        for r, ids in rows
    ]
    rises = sorted((r for r in ranked if r.pct >= SMALLEST), key=lambda r: (-r.pct, r.series_key))[:limit]
    falls = sorted((r for r in ranked if r.pct <= -SMALLEST), key=lambda r: (r.pct, r.series_key))[:limit]
    return out(
        MoversWindow(from_date=from_day, to_date=to_day, basis=BASIS),
        (len(ranked), left_out, guarded),
        rises,
        falls,
    )
