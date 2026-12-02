"""H06 (promotion end), H09 (local competition) and H12 (documented cost): hypotheses the public data cannot test.
They read verified analyst records (structured rows from an authorized document attached to the case) and, for H06,
the promo flag of the observations. An unverified record is listed but never used as evidence; without a verified
record the hypothesis is INSUFFICIENT_DATA with an evidence request, never rejected."""

from __future__ import annotations

import math
from datetime import date
from typing import Any

from xray.contracts.hypotheses import DateRange, HypothesisVersionOut, OpenRef
from xray.modules.hypotheses.evaluators.base import (
    EVENT_OBSERVATIONS,
    MATERIAL_PCT,
    SAME_MOVE_PP,
    Draft,
    EvalContext,
    Link,
    Metric,
    Outcome,
    RecordIn,
    Test,
    entity_changes,
    estimate_class,
    evaluated,
    insufficient,
    median,
    parameter,
    requirement,
)

EARTH_KM = 6371.0088


# Code version of every method this module implements; seeding refuses a registry version whose method_version differs.
METHODS = {
    "promotion.regular_price_return": "1.0.0",
    "geography.distance_competitors": "1.0.0",
    "enterprise.documented_cost": "1.0.0",
}


def _record_draft(ctx: EvalContext, record: RecordIn, rows: list[Any], title: str) -> Draft:
    values: dict[str, float | int | str | bool | None] = {"rows": len(rows), "verified": record.verified}
    return Draft(
        key=f"record:{record.record_id}",
        kind="analyst_record",
        data_class=record.data_class,
        title_uz=f"{title}: {record.title}",
        values=values,
        dataset_id=None,
        observation_count=len(rows),
        method_id="analyst.record",
        method_version="1.0.0",
        open_ref=OpenRef(kind="case_evidence", id=record.attachment_evidence_id)
        if record.attachment_evidence_id
        else OpenRef(kind="none"),
    )


def _unverified_note(ctx: EvalContext, hypothesis_id: str, kind: str) -> list[str]:
    pending = [
        r
        for r in ctx.records
        if hypothesis_id in r.hypothesis_ids and not r.verified and any(row.kind == kind for row in r.rows)
    ]
    return [f"Tasdiqlanmagan yozuv dalil sifatida ishlatilmadi: {r.title}." for r in pending]


def _verified(ctx: EvalContext, hypothesis_id: str, kind: str) -> list[tuple[RecordIn, Any]]:
    return [(r, row) for r, row in ctx.records_for(hypothesis_id, kind) if r.verified]


# ------------------------------------------------------------------------------------------------ H06


def _regular_price(ctx: EvalContext, entity: str, before: date) -> float | None:
    """The entity's last observed price without a promotion (promo = no) before the base date."""
    e = ctx.event
    row = ctx.con.execute(
        "SELECT median(price_value) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
        " AND price_type = ? AND entity_id = ? AND eligible AND lower(promo) = 'no' AND obs_date = ("
        " SELECT max(obs_date) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? AND price_type = ?"
        " AND entity_id = ? AND eligible AND lower(promo) = 'no' AND obs_date < ?)",
        [e.source_dataset_ids[0], e.product_key, e.price_type, entity] * 2 + [before],
    ).fetchone()
    return None if row is None or row[0] is None else float(row[0])


def promotion(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e = ctx.event
    tolerance = float(parameter(version, "H06.R2", "regular_tolerance_pct"))
    base_day = e.baseline_period.start
    rows = ctx.rows
    end_day = rows["obs_date"].max()
    records = {
        row.entity_id: (record, row)
        for record, row in _verified(ctx, "H06", "promotion")
        if row.product_key == e.product_key
    }
    receipts = requirement(
        version, "H06.R3", False, "fiscal_receipt_check to‘plamida bu sotuvchi uchun chek yo‘q"
    )
    verdicts: dict[str, tuple[str, str]] = {}
    drafts: dict[str, Draft] = {}
    notes: list[str] = []
    for entity in e.enterprise_ids:
        own = rows[rows["entity_id"] == entity]
        at_base, at_end = own[own["obs_date"] == base_day], own[own["obs_date"] == end_day]
        if at_base.empty or at_end.empty:
            continue
        p_end = float(at_end["price_value"].median())
        if entity in records:
            record, row = records[entity]
            on_base = row.promotion_start <= base_day <= row.promotion_end
            on_end = row.promotion_start <= end_day <= row.promotion_end
            regular: float | None = float(row.regular_price)
            draft = _record_draft(ctx, record, [row], "Aksiya yozuvi")
            drafts[draft.key] = draft
            key = draft.key
        else:
            flags_base = set(at_base["promo"].dropna().astype(str).str.lower())
            flags_end = set(at_end["promo"].dropna().astype(str).str.lower())
            if (
                not flags_base <= {"yes", "no"}
                or not flags_end <= {"yes", "no"}
                or not flags_base
                or not flags_end
            ):
                continue
            on_base, on_end = "yes" in flags_base, "yes" in flags_end
            regular = _regular_price(ctx, entity, base_day)
            key = "observations:promo"
            if key not in drafts:
                drafts[key] = Draft(
                    key=key,
                    kind="source_observations",
                    data_class=ctx.data_class,
                    title_uz="Kuzatuvlardagi aksiya belgisi",
                    values={"entities": 0},
                    dataset_id=e.source_dataset_ids[0],
                    observation_ids=list(e.source_observation_ids),
                    observation_count=e.source_observation_count,
                    open_ref=OpenRef(kind="lineage", dataset_id=e.source_dataset_ids[0]),
                    derived_from=[EVENT_OBSERVATIONS],
                )
            drafts[key].values["entities"] = int(drafts[key].values["entities"] or 0) + 1
        if regular is None:
            notes.append(f"{entity}: aksiyadan oldingi odatiy narx kuzatilmagan.")
            continue
        gap = 100.0 * (p_end / regular - 1.0)
        if on_base and not on_end and abs(gap) <= tolerance:
            verdicts[entity] = ("SUPPORTS", key)
        elif (not on_base and not on_end and gap > tolerance) or gap > tolerance:
            verdicts[entity] = ("CONTRADICTS", key)
        else:
            verdicts[entity] = ("UNRESOLVED", key)
    if not verdicts:
        reason = "Aksiya holati (baza va oxir) yoki odatiy narx ma’lum emas; promo = unknown hisoblanmaydi."
        return insufficient(
            reason,
            [
                requirement(version, "H06.R1", False, "aksiya holati yoki tasdiqlangan aksiya yozuvi yo‘q"),
                requirement(version, "H06.R2", False, "; ".join(notes) or "odatiy narx yo‘q"),
                receipts,
            ],
            limitations_uz=_unverified_note(ctx, "H06", "promotion"),
        )
    kinds = {v for v, _ in verdicts.values()}
    links = sorted({(key, rel) for rel, key in verdicts.values()})
    if kinds == {"SUPPORTS"}:
        assessment, reason = "SUPPORTING_EVIDENCE", "Baza aksiyada, oxirgi narx odatiy narxga qaytgan."
    elif kinds == {"CONTRADICTS"}:
        assessment, reason = "CONTRADICTING_EVIDENCE", "Oxirgi narx aksiyadan oldingi odatiy narxdan yuqori."
    elif "SUPPORTS" in kinds and "CONTRADICTS" in kinds:
        assessment, reason = (
            "MIXED_EVIDENCE",
            "Sotuvchilar orasida aksiyadan qaytish ham, yangi o‘sish ham bor.",
        )
    else:
        assessment, reason = "INCONCLUSIVE", "Aksiya holati harakatni ajratmaydi."
    reqs = [
        requirement(version, "H06.R1", True, f"aksiya holati ma’lum sotuvchilar: {len(verdicts)}"),
        requirement(version, "H06.R2", True, "odatiy narx ma’lum"),
        receipts,
    ]
    counts = {
        k: sum(1 for v, _ in verdicts.values() if v == k) for k in ("SUPPORTS", "CONTRADICTS", "UNRESOLVED")
    }
    outcome = {"SUPPORTING_EVIDENCE": "supports", "CONTRADICTING_EVIDENCE": "contradicts"}.get(
        assessment, "inconclusive"
    )
    test = Test(
        "H06.regular_return",
        "Odatiy narxga qaytish",
        version.method_id,
        version.method_version,
        outcome,
        {"supports": counts["SUPPORTS"], "contradicts": counts["CONTRADICTS"], "tolerance_pct": tolerance},
        reason,
        sorted(drafts),
    )
    return evaluated(
        assessment,
        reason,
        reqs,
        drafts=list(drafts.values()),
        links=[Link(k, rel) for k, rel in links],
        tests=[test],
        limitations_uz=notes + _unverified_note(ctx, "H06", "promotion"),
        datasets_read={e.source_dataset_ids[0]},
    )


# ------------------------------------------------------------------------------------------------ H09


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(h))


def local_competition(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e = ctx.event
    radius = float(parameter(version, "H09.R2", "radius_km"))
    min_competitors = int(parameter(version, "H09.R2", "min_competitors"))
    coverage_needed = float(parameter(version, "H09.R1", "min_location_coverage"))
    located = {row.entity_id: (record, row) for record, row in _verified(ctx, "H09", "location")}
    changes = entity_changes(ctx)
    targets = [x for x in e.enterprise_ids if x in located and x in changes]
    others = [x for x in changes if x not in e.enterprise_ids]
    covered = [x for x in others if x in located]
    share = len(covered) / len(others) if others else 0.0
    if not targets or share < coverage_needed:
        detail = (
            f"joylashuvi tasdiqlangan hodisa sotuvchilari: {len(targets)}; boshqa sotuvchilar qamrovi: "
            f"{len(covered)}/{len(others)} (kerak: {coverage_needed:.0%})"
        )
        return insufficient(
            "Raqobatchilar joylashuvi yetarli emas: "
            + detail
            + ". Tuman chegarasi bozor emas (README qarori 22).",
            [
                requirement(version, "H09.R1", False, detail),
                requirement(version, "H09.R2", False, "radius tahlili yo‘q"),
            ],
            limitations_uz=_unverified_note(ctx, "H09", "location"),
        )
    market = median([changes[x][2] for x in changes])
    rows: list[tuple[str, int, float, float | None]] = []
    for target in targets:
        here = (located[target][1].latitude, located[target][1].longitude)
        near = [x for x in covered if _km(here, (located[x][1].latitude, located[x][1].longitude)) <= radius]
        rows.append(
            (target, len(near), changes[target][2], median([changes[x][2] for x in near]) if near else None)
        )
    record_keys = sorted({f"record:{located[x][0].record_id}" for x in [*targets, *covered]})
    drafts = {}
    for x in [*targets, *covered]:
        record = located[x][0]
        key = f"record:{record.record_id}"
        if key not in drafts:
            drafts[key] = _record_draft(
                ctx, record, [r for r in record.rows if r.kind == "location"], "Joylashuv yozuvi"
            )
    key = "test:local_competition"
    target, near_count, own_move, near_move = rows[0]
    analysis = Draft(
        key=key,
        kind="analytic_result",
        data_class=estimate_class(ctx.data_class),
        title_uz=f"{radius:g} km radiusdagi raqobatchilar harakati",
        values={
            "entity": target,
            "competitors_in_radius": near_count,
            "own_change_pct": round(own_move, 6),
            "competitors_median_change_pct": None if near_move is None else round(near_move, 6),
            "market_median_change_pct": round(market, 6),
            "location_coverage": round(share, 6),
        },
        units={"own_change_pct": "%", "competitors_median_change_pct": "%", "market_median_change_pct": "%"},
        dataset_id=e.source_dataset_ids[0],
        method_id=version.method_id,
        method_version=version.method_version,
        parameters={"radius_km": radius, "min_competitors": min_competitors},
        period=DateRange(start=e.baseline_period.start, end=e.observation_end),
        open_ref=OpenRef(kind="lineage", dataset_id=e.source_dataset_ids[0]),
        derived_from=[EVENT_OBSERVATIONS, *record_keys],
    )
    if near_count < min_competitors and own_move - market >= SAME_MOVE_PP:
        verdict = (
            "SUPPORTING_EVIDENCE",
            "SUPPORTS",
            "supports",
            f"Radius ichida raqobatchilar {near_count} ta, sotuvchi harakati bozor medianasidan "
            f"{own_move - market:.2f} p.p. katta.",
        )
    elif (
        near_count >= min_competitors and near_move is not None and abs(near_move - own_move) <= SAME_MOVE_PP
    ):
        verdict = (
            "CONTRADICTING_EVIDENCE",
            "CONTRADICTS",
            "contradicts",
            "Radius ichidagi raqobatchilar ham shunday o‘zgargan: mahalliy hukmronlik izohi zaif.",
        )
    else:
        verdict = ("INCONCLUSIVE", "UNRESOLVED", "inconclusive", "Radius tahlili harakatni ajratmaydi.")
    assessment, relationship, outcome, reason = verdict
    test = Test(
        "H09.radius",
        "Radius ichidagi raqobat",
        version.method_id,
        version.method_version,
        outcome,
        {"competitors_in_radius": near_count, "own_minus_market_pp": round(own_move - market, 6)},
        reason,
        [key],
    )
    limitations = (
        [f"Joylashuvi kiritilmagan {len(others) - len(covered)} sotuvchi hisobga olinmagan."]
        if len(covered) < len(others)
        else []
    )
    return evaluated(
        assessment,
        reason,
        [
            requirement(version, "H09.R1", True, f"qamrov {len(covered)}/{len(others)}"),
            requirement(version, "H09.R2", True, f"radius ichida: {near_count}"),
        ],
        drafts=[*drafts.values(), analysis],
        links=[Link(key, relationship)],
        tests=[test],
        metrics=[Metric("competitors_in_radius", "Radius ichidagi raqobatchilar", near_count, key)],
        limitations_uz=limitations + _unverified_note(ctx, "H09", "location"),
        datasets_read={e.source_dataset_ids[0]},
    )


# ------------------------------------------------------------------------------------------------ H12


def documented_cost(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e = ctx.event
    window = DateRange(start=e.baseline_period.start, end=e.observation_end)
    usable = [
        (r, row)
        for r, row in _verified(ctx, "H12", "cost")
        if row.entity_id in e.enterprise_ids
        and row.product_key in (None, e.product_key)
        and row.period_start <= window.end
        and row.period_end >= window.start
    ]
    if not usable:
        return insufficient(
            "Hodisa sotuvchisi va davri bo‘yicha tasdiqlangan xarajat yozuvi yo‘q.",
            [requirement(version, "H12.R1", False, "tasdiqlangan xarajat yozuvi yo‘q")],
            limitations_uz=_unverified_note(ctx, "H12", "cost"),
        )
    move = e.percentage_change
    links: list[Link] = []
    drafts: dict[str, Draft] = {}
    states: list[str] = []
    for record, row in usable:
        draft = drafts.setdefault(
            f"record:{record.record_id}", _record_draft(ctx, record, [row], "Xarajat yozuvi")
        )
        draft.values[f"{row.cost_item}_change_pct"] = round(row.change_pct, 6)
        draft.units[f"{row.cost_item}_change_pct"] = "%"
        ratio = row.change_pct / move if abs(move) >= MATERIAL_PCT else None
        if abs(row.change_pct) < MATERIAL_PCT or (ratio is not None and ratio < 0):
            states.append("CONTRADICTS")
        elif ratio is not None and 0.5 <= ratio <= 1.5:
            states.append("SUPPORTS")
        else:
            states.append("CONSISTENT_WITH")
    for key in drafts:
        own = [s for (r, _), s in zip(usable, states, strict=True) if f"record:{r.record_id}" == key]
        rel = (
            "SUPPORTS"
            if "SUPPORTS" in own and "CONTRADICTS" not in own
            else (
                "CONTRADICTS"
                if set(own) == {"CONTRADICTS"}
                else ("UNRESOLVED" if "CONTRADICTS" in own else "CONSISTENT_WITH")
            )
        )
        links.append(Link(key, rel))
    kinds = set(states)
    if kinds in ({"SUPPORTS"}, {"SUPPORTS", "CONSISTENT_WITH"}):
        assessment, reason = (
            "SUPPORTING_EVIDENCE",
            "Hujjatlangan xarajat o‘zgarishi harakat bilan bir yo‘nalishda va mos kattalikda.",
        )
    elif kinds == {"CONTRADICTS"}:
        assessment, reason = (
            "CONTRADICTING_EVIDENCE",
            "Hujjatlangan xarajat o‘zgarmagan yoki harakatga qarama-qarshi.",
        )
    elif "CONTRADICTS" in kinds:
        assessment, reason = "MIXED_EVIDENCE", "Xarajat yozuvlari turli yo‘nalishni ko‘rsatadi."
    else:
        assessment, reason = (
            "CONSISTENT_WITH_AVAILABLE_DATA",
            "Xarajat bir yo‘nalishda, lekin kattaligi harakatning 50–150 % idan tashqarida.",
        )
    outcome = {
        "SUPPORTING_EVIDENCE": "supports",
        "CONTRADICTING_EVIDENCE": "contradicts",
        "CONSISTENT_WITH_AVAILABLE_DATA": "consistent",
    }.get(assessment, "inconclusive")
    test = Test(
        "H12.documented_cost",
        "Hujjatlangan xarajat va harakat",
        version.method_id,
        version.method_version,
        outcome,
        {"records": len(usable), "event_change_pct": move},
        reason,
        sorted(drafts),
    )
    return evaluated(
        assessment,
        reason,
        [requirement(version, "H12.R1", True, f"tasdiqlangan xarajat qatorlari: {len(usable)}")],
        drafts=list(drafts.values()),
        links=links,
        tests=[test],
        limitations_uz=[
            "Xarajat moddalarining tannarxdagi ulushi noma’lum: foizlar to‘g‘ridan-to‘g‘ri taqqoslanadi."
        ]
        + _unverified_note(ctx, "H12", "cost"),
    )
