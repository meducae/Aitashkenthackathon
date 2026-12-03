"""H08 (centralized chain pricing), H10 (price leadership) and H11 (residual synchronization): market structure read
from the event's product series. Ownership merges only verified links (the snapshot's owner_verified or a verified
analyst ownership record); similar names or prices never merge sellers. A positive result is a lead for an analyst,
never a finding of coordination."""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from xray.contracts.hypotheses import (
    BenchmarkDefinition,
    BenchmarkExclusion,
    BenchmarkMember,
    DateRange,
    HypothesisVersionOut,
    OpenRef,
)
from xray.modules.hypotheses.evaluators.base import (
    EVENT_OBSERVATIONS,
    MATERIAL_PCT,
    SAME_MOVE_PP,
    Draft,
    EvalContext,
    Link,
    Metric,
    Outcome,
    Test,
    entity_changes,
    estimate_class,
    evaluated,
    insufficient,
    median,
    parameter,
    requirement,
)
from xray.modules.screening.signals import residual
from xray.modules.screening.signals.ownership import OwnershipView
from xray.modules.screening.stats.obs_series import grid_for

FDR = 0.05
PERMUTATIONS = 999
LEADER_LOOKBACK_DAYS = 120


# Code version of every method this module implements; seeding refuses a registry version whose method_version differs.
METHODS = {
    "ownership.within_between": "1.0.0",
    "strategic.leader_follower": "1.1.0",
    "screening.residual_synchronization": "1.0.0",
}


def _units(ctx: EvalContext, entity_ids: list[str]) -> dict[str, tuple[str, bool]]:
    return {e: ctx.competitor_unit(e) for e in entity_ids}


def _member(unit: str, entities: list[str], ctx: EvalContext) -> BenchmarkMember:
    labels = [ctx.known[e].display_label if e in ctx.known else e for e in entities]
    return BenchmarkMember(unit_id=unit, entity_ids=sorted(entities), label=", ".join(sorted(labels)[:4]))


# ------------------------------------------------------------------------------------------------ H08


def chain_pricing(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e = ctx.event
    if e.owner_verification == "aggregate":
        return Outcome(
            status="NOT_APPLICABLE", reason_uz="Agregat (o‘rtacha) qator: tarmoq egaligi qo‘llanmaydi."
        )
    changes = entity_changes(ctx)
    units = _units(ctx, sorted(changes))
    event_units = {units[x][0] for x in e.enterprise_ids if x in units and units[x][1]}
    groups: dict[str, list[str]] = {}
    for entity, (unit, verified) in units.items():
        if verified:
            groups.setdefault(unit, []).append(entity)
    chains = {u: sorted(m) for u, m in groups.items() if u in event_units and len(m) >= 2}
    key = "test:chain_pricing"
    if not chains:
        all_verified = bool(e.enterprise_ids) and all(units.get(x, ("", False))[1] for x in e.enterprise_ids)
        if all_verified and len(event_units) == len(e.enterprise_ids):
            reqs = [
                requirement(
                    version,
                    "H08.R1",
                    True,
                    f"hodisa birliklari {len(event_units)} ta turli tasdiqlangan egaga tegishli",
                ),
                requirement(version, "H08.R2", True, "filiallar yo‘q"),
            ]
            draft = Draft(
                key,
                "quality_check",
                ctx.data_class,
                "Egalik tekshiruvi",
                {"event_units": len(event_units), "chains": 0},
                derived_from=[EVENT_OBSERVATIONS],
                method_id=version.method_id,
                method_version=version.method_version,
            )
            return evaluated(
                "CONTRADICTING_EVIDENCE",
                "Hodisa korxonalari turli tasdiqlangan egalarga tegishli va filiallari yo‘q.",
                reqs,
                drafts=[draft],
                links=[Link(key, "CONTRADICTS")],
            )
        return insufficient(
            "Hodisa korxonalarining kamida ikkitasi bitta tasdiqlangan egaga tegishli emas yoki egalik tasdiqlanmagan "
            "(o‘xshash nom yoki narx egalikni bildirmaydi).",
            [
                requirement(version, "H08.R1", False, "tasdiqlangan umumiy ega topilmadi"),
                requirement(version, "H08.R2", False, "ega ichidagi taqqoslash yo‘q"),
            ],
        )
    unit = max(sorted(chains), key=lambda u: len(chains[u]))
    members = chains[unit]
    within = [changes[m][2] for m in members]
    spread = max(within) - min(within)
    owner_median = median(within)
    others: dict[str, list[float]] = {}
    for entity, (u, _) in units.items():
        if u != unit:
            others.setdefault(u, []).append(changes[entity][2])
    other_moves = {u: median(v) for u, v in others.items()}
    other_median = median(list(other_moves.values())) if other_moves else None
    gap = None if other_median is None else owner_median - other_median
    draft = Draft(
        key=key,
        kind="analytic_result",
        data_class=estimate_class(ctx.data_class),
        title_uz="Bir ega filiallari va boshqa egalar harakati",
        values={
            "owner_unit": unit,
            "branches": len(members),
            "within_owner_spread_pp": round(spread, 6),
            "owner_median_change_pct": round(owner_median, 6),
            "other_units": len(other_moves),
            "other_median_change_pct": None if other_median is None else round(other_median, 6),
            "gap_pp": None if gap is None else round(gap, 6),
        },
        units={
            "within_owner_spread_pp": "p.p.",
            "owner_median_change_pct": "%",
            "other_median_change_pct": "%",
            "gap_pp": "p.p.",
        },
        dataset_id=e.source_dataset_ids[0],
        period=DateRange(start=e.baseline_period.start, end=e.observation_end),
        method_id=version.method_id,
        method_version=version.method_version,
        parameters={"same_move_pp": SAME_MOVE_PP, "material_pct": MATERIAL_PCT},
        open_ref=OpenRef(kind="lineage", dataset_id=e.source_dataset_ids[0]),
        derived_from=[EVENT_OBSERVATIONS],
    )
    benchmark = BenchmarkDefinition(
        rule_uz="Boshqa egalar (tasdiqlangan ega bo‘yicha birlashtirilgan) va egasi tasdiqlanmagan alohida korxonalar.",
        members=[
            _member(u, [x for x, (uu, _) in units.items() if uu == u], ctx) for u in sorted(other_moves)
        ],
        excluded=[BenchmarkExclusion(unit_id=unit, reason_uz="tekshirilayotgan eganing filiallari")],
        data_class=ctx.data_class,
        price_type=e.price_type,
        freq=e.observation_frequency,
        comparability_note_uz="Bir mahsulot kaliti va narx turi; har bir korxonaning o‘z baza va oxirgi kuzatuvi.",
    )
    reqs = [
        requirement(version, "H08.R1", True, f"{unit}: {len(members)} ta filial"),
        requirement(version, "H08.R2", len(other_moves) >= 2, f"boshqa birliklar: {len(other_moves)}"),
    ]
    metrics = [
        Metric("within_owner_spread_pp", "Ega ichidagi tarqoqlik", round(spread, 6), key, "p.p."),
        Metric("gap_pp", "Ega va boshqalar farqi", None if gap is None else round(gap, 6), key, "p.p."),
    ]
    common: dict[str, Any] = {
        "drafts": [draft],
        "metrics": metrics,
        "benchmark": benchmark,
        "datasets_read": {e.source_dataset_ids[0]},
    }
    if spread > SAME_MOVE_PP:
        outcome = (
            "CONTRADICTING_EVIDENCE",
            "CONTRADICTS",
            "contradicts",
            f"Bir ega filiallari turlicha o‘zgargan (tarqoqlik {spread:.2f} p.p.).",
        )
    elif abs(owner_median) < MATERIAL_PCT:
        outcome = ("INCONCLUSIVE", "UNRESOLVED", "inconclusive", "Filiallar narxi sezilarli o‘zgarmagan.")
    elif len(other_moves) < 2:
        outcome = (
            "CONSISTENT_WITH_AVAILABLE_DATA",
            "CONSISTENT_WITH",
            "consistent",
            "Filiallar birga o‘zgargan; boshqa egalar bilan taqqoslash uchun birliklar yetarli emas.",
        )
    elif gap is not None and abs(gap) >= SAME_MOVE_PP:
        outcome = (
            "SUPPORTING_EVIDENCE",
            "SUPPORTS",
            "supports",
            f"Bir ega filiallari birga o‘zgargan, boshqa egalar esa {abs(gap):.2f} p.p. farq bilan.",
        )
    else:
        outcome = (
            "CONSISTENT_WITH_AVAILABLE_DATA",
            "CONSISTENT_WITH",
            "consistent",
            "Filiallar birga o‘zgargan, lekin boshqa egalar ham shunday: umumiy omil muqobil izoh.",
        )
    assessment, relationship, test_outcome, reason = outcome
    test = Test(
        "H08.within_between",
        "Ega ichidagi va egalar orasidagi harakat",
        version.method_id,
        version.method_version,
        test_outcome,
        {"within_owner_spread_pp": round(spread, 6), "gap_pp": None if gap is None else round(gap, 6)},
        reason,
        [key],
    )
    return evaluated(assessment, reason, reqs, links=[Link(key, relationship)], tests=[test], **common)


# ------------------------------------------------------------------------------------------------ series by unit


def _unit_series(
    ctx: EvalContext, start: date | None, verified_only: bool
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Per competitor unit and period (the event's frequency): the median of its entities' period medians."""
    e = ctx.event
    params: list[Any] = [e.source_dataset_ids[0], e.product_key, e.price_type, e.observation_end]
    where = ""
    if start is not None:
        where = " AND obs_date >= ?"
        params.append(start)
    period = {
        "day": "obs_date",
        "week": "CAST(date_trunc('week', obs_date) AS DATE)",
        "month": "CAST(date_trunc('month', obs_date) AS DATE)",
    }[e.observation_frequency]
    frame = ctx.con.execute(
        f"SELECT entity_id, {period} AS period, median(price_value) AS p FROM obs.price_observations"
        f" WHERE dataset_id = ? AND product_key = ? AND price_type = ? AND eligible AND price_value > 0"
        f" AND obs_date <= ?{where} GROUP BY 1, 2 ORDER BY 1, 2",
        params,
    ).df()
    frame["period"] = pd.to_datetime(frame["period"]).dt.date
    unit_of: dict[str, str] = {}
    for entity in frame["entity_id"].unique():
        unit, verified = ctx.competitor_unit(str(entity))
        if verified or not verified_only:
            unit_of[str(entity)] = unit
    frame = frame[frame["entity_id"].isin(list(unit_of))]
    frame = frame.assign(unit=frame["entity_id"].map(unit_of))
    by_unit = frame.groupby(["unit", "period"], as_index=False)["p"].median()
    return by_unit, unit_of


def _grid_positions(ctx: EvalContext, periods: list[date]) -> np.ndarray:
    grid = grid_for(ctx.con, ctx.info, ctx.event.observation_frequency)
    return grid.index(periods)


# ------------------------------------------------------------------------------------------------ H11


def residual_sync(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e = ctx.event
    if e.owner_verification == "aggregate":
        return Outcome(
            status="NOT_APPLICABLE",
            reason_uz="Agregat (o‘rtacha) qator: sotuvchilar sinxronligi qo‘llanmaydi.",
        )
    min_units = int(parameter(version, "H11.R1", "min_units"))
    min_overlap = int(parameter(version, "H11.R2", "min_overlap"))
    by_unit, unit_of = _unit_series(ctx, None, verified_only=True)
    units = sorted(by_unit["unit"].unique())
    event_units = sorted({unit_of[x] for x in e.enterprise_ids if x in unit_of})
    if len(units) < min_units or not event_units:
        detail = f"tasdiqlangan mustaqil egalar: {len(units)} (kerak: {min_units}); hodisa birliklari tasdiqlangan: {len(event_units)}"
        return insufficient(
            "Mustaqil korxonalar tasdiqlanmagan: qoldiq sinxronligi baholanmaydi. " + detail + ".",
            [
                requirement(version, "H11.R1", False, detail),
                requirement(version, "H11.R2", False, "juftliklar tuzilmadi"),
            ],
        )
    rows: list[dict[str, Any]] = []
    for unit, group in by_unit.groupby("unit", sort=True):
        part = group.sort_values("period")
        pos = _grid_positions(ctx, part["period"].tolist())
        prices = part["p"].to_numpy(float)
        for i in range(len(part)):
            consecutive = i > 0 and pos[i] - pos[i - 1] == 1
            lr = math.log(prices[i] / prices[i - 1]) if i > 0 else None
            rows.append(
                {
                    "seller_inn": unit,
                    "product_key": e.product_key,
                    "week": part["period"].iloc[i],
                    "prev_week": part["period"].iloc[i - 1] if i > 0 else None,
                    "lr": lr,
                    "consecutive": consecutive,
                }
            )
    frame = pd.DataFrame(rows)
    ownership = OwnershipView(links=())
    result = residual.residual_pairs(
        frame, ownership, min_overlap=min_overlap, permutations=PERMUTATIONS, fdr=FDR
    )
    involved = [p for p in result.pairs if p.unit_a in event_units or p.unit_b in event_units]
    if not involved:
        detail = f"hodisa birliklari uchun kamida {min_overlap} umumiy davrli juftlik yo‘q"
        return insufficient(
            "Qoldiq juftliklari uchun umumiy davrlar yetarli emas: " + detail + ".",
            [
                requirement(version, "H11.R1", True, f"tasdiqlangan mustaqil egalar: {len(units)}"),
                requirement(version, "H11.R2", False, detail),
            ],
        )
    inside = [p for p in involved if p.unit_a in event_units and p.unit_b in event_units]
    flagged_inside = [p for p in inside if p.flagged]
    flagged_any = [p for p in involved if p.flagged]
    best = min(involved, key=lambda p: (p.q_value, p.unit_a, p.unit_b))
    key = "test:residual_sync"
    draft = Draft(
        key=key,
        kind="analytic_result",
        data_class=estimate_class(ctx.data_class),
        title_uz="Bozor medianasidan qoldiqlar sinxronligi (aylanma siljish, Benjamini–Hochberg)",
        values={
            "units": len(units),
            "event_units": len(event_units),
            "pairs_tested": len(involved),
            "pairs_flagged": len(flagged_any),
            "pairs_flagged_within_event": len(flagged_inside),
            "best_rho": round(best.rho, 6),
            "best_q_value": round(best.q_value, 6),
            "best_overlap": best.overlap,
        },
        dataset_id=e.source_dataset_ids[0],
        method_id=residual.METHOD_ID,
        method_version=residual.METHOD_VERSION,
        parameters={
            "min_overlap": min_overlap,
            "permutations": PERMUTATIONS,
            "fdr": FDR,
            "min_market_units": residual.MIN_MARKET_UNITS,
        },
        limitations_uz=["Ijobiy natija kelishuv isboti emas: tahlilchi tekshiruvi uchun signal."],
        open_ref=OpenRef(kind="lineage", dataset_id=e.source_dataset_ids[0]),
        derived_from=[EVENT_OBSERVATIONS],
    )
    benchmark = BenchmarkDefinition(
        rule_uz="Bozor medianasi: har bir davrda kamida 3 mustaqil birlik; faqat tasdiqlangan egalar, ega bo‘yicha birlashtirilgan.",
        members=[_member(u, [x for x, uu in unit_of.items() if uu == u], ctx) for u in units],
        excluded=[],
        data_class=ctx.data_class,
        price_type=e.price_type,
        freq=e.observation_frequency,
        comparability_note_uz="Bir mahsulot kaliti va narx turi; qo‘shni davrlar orasidagi Δlog; bo‘shliq o‘zgarishni uzadi.",
    )
    reqs = [
        requirement(version, "H11.R1", True, f"tasdiqlangan mustaqil egalar: {len(units)}"),
        requirement(version, "H11.R2", True, f"sinalgan juftliklar: {len(involved)}"),
    ]
    metrics = [
        Metric("pairs_flagged", "BH dan keyin ahamiyatli juftliklar", len(flagged_any), key),
        Metric("best_q_value", "Eng kichik q qiymati", round(best.q_value, 6), key),
    ]
    if flagged_inside:
        result_ = (
            "SUPPORTING_EVIDENCE",
            "SUPPORTS",
            "supports",
            f"Hodisa birliklari orasida {len(flagged_inside)} juftlik qoldiqlari g‘ayrioddiy sinxron (BH q ≤ {FDR}). "
            "Bu kelishuv isboti emas: tahlilchi ko‘rib chiqishi tavsiya etiladi.",
        )
    elif flagged_any:
        result_ = (
            "CONSISTENT_WITH_AVAILABLE_DATA",
            "CONSISTENT_WITH",
            "consistent",
            "Hodisa birligi va boshqa birlik orasida sinxron juftlik bor, hodisa birliklari orasida yo‘q.",
        )
    else:
        result_ = (
            "CONTRADICTING_EVIDENCE",
            "CONTRADICTS",
            "contradicts",
            "Umumiy omillar olib tashlangandan keyin hodisa birliklarining qoldiqlari sinxron emas.",
        )
    assessment, relationship, outcome, reason = result_
    test = Test(
        "H11.residual_correlation",
        "Qoldiq korrelyatsiyasi",
        residual.METHOD_ID,
        residual.METHOD_VERSION,
        outcome,
        {"pairs_tested": len(involved), "pairs_flagged": len(flagged_any)},
        reason,
        [key],
    )
    return evaluated(
        assessment,
        reason,
        reqs,
        drafts=[draft],
        links=[Link(key, relationship)],
        tests=[test],
        metrics=metrics,
        benchmark=benchmark,
        datasets_read={e.source_dataset_ids[0]},
    )


# ------------------------------------------------------------------------------------------------ H10


def leadership(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e = ctx.event
    min_units = int(parameter(version, "H10.R1", "min_units"))
    min_changes = int(parameter(version, "H10.R2", "min_leader_changes"))
    window = int(parameter(version, "H10.R2", "response_days"))
    threshold = float(parameter(version, "H10.R2", "min_change_pct"))
    if e.observation_frequency != "day":
        return insufficient(
            "Narx yetakchiligi kunlik qatorlarni talab qiladi; hodisa qatori kunlik emas.",
            [
                requirement(version, "H10.R1", False, f"qator chastotasi: {e.observation_frequency}"),
                requirement(version, "H10.R2", False, "kunlik o‘zgarishlar yo‘q"),
            ],
        )
    start = e.observation_start - timedelta(days=LEADER_LOOKBACK_DAYS)
    by_unit, _ = _unit_series(ctx, start, verified_only=False)
    units = sorted(by_unit["unit"].unique())
    if len(units) < min_units:
        detail = f"kunlik qatorli mustaqil birliklar: {len(units)} (kerak: {min_units})"
        return insufficient(
            "Taqqoslash uchun birliklar yetarli emas: " + detail + ".",
            [
                requirement(version, "H10.R1", False, detail),
                requirement(version, "H10.R2", False, "yetakchi aniqlanmadi"),
            ],
        )
    all_periods = sorted(by_unit["period"].unique())
    pos_of = dict(zip(all_periods, _grid_positions(ctx, all_periods).tolist(), strict=True))
    start_pos = min((p for d, p in pos_of.items() if d >= e.observation_start), default=None)
    end_pos = max((p for d, p in pos_of.items() if d <= e.observation_end), default=None)
    changes: dict[str, dict[int, int]] = {}  # unit -> grid position -> direction
    pairs_in_window = 0  # day-to-day changes ending in the event window; a gap is never a change (1.1.0)
    for unit, group in by_unit.groupby("unit", sort=True):
        part = group.sort_values("period")
        pos = [pos_of[p] for p in part["period"]]
        prices = part["p"].to_numpy(float)
        moves: dict[int, int] = {}
        for i in range(1, len(part)):
            if pos[i] - pos[i - 1] == 1:
                if start_pos is not None and end_pos is not None and start_pos <= pos[i] <= end_pos:
                    pairs_in_window += 1
                r = 100.0 * (prices[i] / prices[i - 1] - 1.0)
                if abs(r) >= threshold:
                    moves[pos[i]] = 1 if r > 0 else -1
        changes[str(unit)] = moves
    firsts: dict[str, int] = {}
    if start_pos is not None and end_pos is not None:
        for u, m in changes.items():
            inside = [p for p in m if start_pos <= p <= end_pos]
            if inside:
                firsts[u] = min(inside)
    if not firsts and not pairs_in_window:
        # Coverage, not behaviour: prices may have moved between non-consecutive deals, but a gap is never filled.
        detail = f"oynada ketma-ket savdo kunlaridagi kuzatuvli birliklar: 0 (birliklar: {len(units)})"
        return insufficient(
            "Hodisa oynasida birliklarning ketma-ket savdo kunlaridagi kuzatuvlari yo‘q: kunlik o‘zgarish "
            "hisoblanmaydi, oraliqli kuzatuvlar to‘ldirilmaydi.",
            [
                requirement(version, "H10.R1", False, detail),
                requirement(version, "H10.R2", False, "oynada kunlik o‘zgarish hisoblanmaydi"),
            ],
        )
    if not firsts:
        key = "test:leadership"
        draft = Draft(
            key,
            "analytic_result",
            estimate_class(ctx.data_class),
            "Narx yetakchiligi (hodisa-vaqt tahlili)",
            {"units": len(units), "day_to_day_changes_in_window": pairs_in_window, "moves_in_window": 0},
            dataset_id=e.source_dataset_ids[0],
            method_id=version.method_id,
            method_version=version.method_version,
            derived_from=[EVENT_OBSERVATIONS],
        )
        return evaluated(
            "INCONCLUSIVE",
            f"Hodisa oynasida hech bir birlik bir savdo kunida {threshold:g} % dan ko‘p o‘zgarmagan: yetakchi va "
            "javob aniqlanmaydi.",
            [
                requirement(version, "H10.R1", True, f"birliklar: {len(units)}"),
                requirement(version, "H10.R2", False, "oynada chegaradan katta kunlik o‘zgarish yo‘q"),
            ],
            drafts=[draft],
            links=[Link(key, "UNRESOLVED")],
        )
    earliest = min(firsts.values())
    leaders = sorted(u for u, p in firsts.items() if p == earliest)
    key = "test:leadership"
    if len(leaders) > 1:
        reason = "Birinchi o‘zgarish bir kunda bir nechta birlikda: kunlik ma’lumotda tartib noma’lum."
        draft = Draft(
            key,
            "analytic_result",
            estimate_class(ctx.data_class),
            "Narx yetakchiligi (hodisa-vaqt tahlili)",
            {"units": len(units), "tied_first_movers": len(leaders)},
            dataset_id=e.source_dataset_ids[0],
            method_id=version.method_id,
            method_version=version.method_version,
            derived_from=[EVENT_OBSERVATIONS],
        )
        return evaluated(
            "INCONCLUSIVE",
            reason,
            [
                requirement(version, "H10.R1", True, f"birliklar: {len(units)}"),
                requirement(version, "H10.R2", False, "yetakchi aniqlanmadi (bir kundagi o‘zgarishlar)"),
            ],
            drafts=[draft],
            links=[Link(key, "UNRESOLVED")],
        )
    leader = leaders[0]
    leader_moves = changes[leader]
    if len(leader_moves) < min_changes:
        detail = f"yetakchining o‘zgarishlari: {len(leader_moves)} (kerak: {min_changes})"
        return insufficient(
            "Nomzod yetakchining narx o‘zgarishlari yetarli emas: " + detail + ".",
            [
                requirement(version, "H10.R1", True, f"birliklar: {len(units)}"),
                requirement(version, "H10.R2", False, detail),
            ],
        )
    followers = [u for u in units if u != leader]
    lo, hi = min(pos_of.values()), max(pos_of.values())
    n = hi - lo + 1

    def share(moves: dict[int, int]) -> float:
        values = []
        for p, direction in moves.items():
            follow = sum(
                1
                for u in followers
                if any(changes[u].get(q) == direction for q in range(p + 1, p + window + 1))
            )
            values.append(follow / len(followers))
        return float(np.mean(values)) if values else 0.0

    observed = share(leader_moves)
    # A shift within the response window keeps the same alignment: only shifts farther than the window form the null.
    shifts = [k for k in range(1, n) if window < k < n - window]
    if len(shifts) < 19:
        detail = f"aylanma siljishlar: {len(shifts)} (kamida 19 kerak: tarix juda qisqa)"
        return insufficient(
            "Ergashish testi uchun kunlik tarix qisqa: " + detail + ".",
            [
                requirement(version, "H10.R1", True, f"birliklar: {len(units)}"),
                requirement(version, "H10.R2", False, detail),
            ],
        )
    null = [share({lo + ((p - lo + k) % n): d for p, d in leader_moves.items()}) for k in shifts]
    p_value = (1 + sum(1 for v in null if v >= observed - 1e-12)) / (1 + len(null))
    null_median = float(np.median(null)) if null else 0.0
    draft = Draft(
        key=key,
        kind="analytic_result",
        data_class=estimate_class(ctx.data_class),
        title_uz="Narx yetakchiligi (hodisa-vaqt tahlili, aylanma siljish)",
        values={
            "leader_unit": leader,
            "leader_changes": len(leader_moves),
            "followers": len(followers),
            "follow_share": round(observed, 6),
            "null_median_share": round(null_median, 6),
            "p_exact": round(p_value, 6),
            "shifts": len(null),
        },
        dataset_id=e.source_dataset_ids[0],
        method_id=version.method_id,
        method_version=version.method_version,
        parameters={
            "response_days": window,
            "min_change_pct": threshold,
            "lookback_days": LEADER_LOOKBACK_DAYS,
            "min_shift": window + 1,
        },
        limitations_uz=[
            "Bir kundagi o‘zgarishlar ergashish deb sanalmaydi (tartib noma’lum).",
            "Narx yetakchiligi kelishuv isboti emas.",
        ],
        open_ref=OpenRef(kind="lineage", dataset_id=e.source_dataset_ids[0]),
        derived_from=[EVENT_OBSERVATIONS],
    )
    if p_value <= 0.05:
        verdict = (
            "SUPPORTING_EVIDENCE",
            "SUPPORTS",
            "supports",
            f"Yetakchi o‘zgarishidan keyin {window} kun ichida ergashish tasodifiy siljishdagidan ko‘p (p = {p_value:.3f}).",
        )
    elif observed <= null_median:
        verdict = (
            "CONTRADICTING_EVIDENCE",
            "CONTRADICTS",
            "contradicts",
            "Ergashish ulushi tasodifiy siljishdagidan katta emas.",
        )
    else:
        verdict = (
            "INCONCLUSIVE",
            "UNRESOLVED",
            "inconclusive",
            f"Ergashish ulushi nol taqsimotidan ajralmaydi (p = {p_value:.3f}).",
        )
    assessment, relationship, outcome, reason = verdict
    test = Test(
        "H10.leader_follower",
        "Yetakchi va ergashuvchilar",
        version.method_id,
        version.method_version,
        outcome,
        {"follow_share": round(observed, 6), "p_exact": round(p_value, 6)},
        reason,
        [key],
    )
    reqs = [
        requirement(version, "H10.R1", True, f"birliklar: {len(units)}"),
        requirement(version, "H10.R2", True, f"yetakchining o‘zgarishlari: {len(leader_moves)}"),
    ]
    metrics = [
        Metric("follow_share", "Ergashish ulushi", round(observed, 6), key),
        Metric("p_exact", "Aylanma siljish p qiymati", round(p_value, 6), key),
    ]
    return evaluated(
        assessment,
        reason,
        reqs,
        drafts=[draft],
        links=[Link(key, relationship)],
        tests=[test],
        metrics=metrics,
        datasets_read={e.source_dataset_ids[0]},
    )
