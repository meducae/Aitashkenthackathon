"""Counterfactual comparison (directive 07, scenario 12): the observed event path against simulated mechanism paths.

POST /hypothesis-evaluations/{id}/counterfactual issues a prefilled, editable ScenarioSpecV1 for the hypothesis's
mechanism (registry `counterfactual_mechanism`) and stores it with its sha256. Runs go through /simulation/*.
POST .../counterfactual/compare takes simulation run ids only: the server loads each run's paths and stored spec from
the simulation service and accepts a run only when its spec equals a spec issued for this event except for shock
values, with shocks on issued mechanisms (a baseline run has none).

Simulation output stays `simulation_output`: it is compared with the observed path, never added to it. A simulated
path that reproduces the observed one shows that the mechanism is sufficient under the stated assumptions, not that it
caused the movement. When several mechanisms (or the no-shock baseline) reproduce the path equally well, the observed
data cannot tell them apart and the comparison says so (observational equivalence).

Reading simulation.results.run_paths (xray-simulation): a path's points come from PathPoint.change_pct and
SimulatedPath.low/high from change_pct_lo/change_pct_hi. Each replicate's change is taken relative to its own first
period; the points are the mean across replicates and the band its 2.5th and 97.5th percentiles, which is Monte Carlo
noise only, with no parameter uncertainty. They are labelled with RunPaths.interval_label («95% oraliq» only with at
least 40 replicates), and RunPaths.notes is appended to the comparison's note. `price_wavg_lo`/`price_wavg_hi` are
never scaled by a base price: those are level percentiles across replicates, and that band would include the
replicates' different starting points. `price_p10`/`price_p90` are the spread of agents' prices within one period and
are never used as an interval."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Connection, RowMapping, select

from xray.contracts.hypotheses import (
    AssumptionOut,
    CounterfactualCompareRequest,
    CounterfactualComparison,
    CounterfactualSpec,
    MarketEvent,
    MechanismFit,
    SimulatedPath,
)
from xray.contracts.simulation import PopulationSpec, ScenarioSpecV1, ShockSpec, ShockUnit
from xray.core.errors import ApiError, Forbidden, NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.timeutil import utcnow
from xray.db.schema import ana, hyp
from xray.modules.hypotheses import service, store
from xray.modules.hypotheses.registry import load_registry
from xray.modules.investigations import api
from xray.modules.investigations.api import Actor
from xray.modules.simulation import results as sim_results
from xray.modules.simulation import runs as sim_runs
from xray.modules.simulation.router import READ as SIMULATION_READ
from xray.modules.simulation.units import RULES, value_range
from xray.warehouse.access import open_snapshot

IDENTIFICATION_NOTE_UZ = (
    "Simulyatsiya kuzatilgan harakatni takrorlashi mexanizm shu farazlarda yetarli ekanini ko‘rsatadi, lekin sababni "
    "isbotlamaydi. Bir nechta mexanizm bir xil yo‘lni bersa, kuzatilgan ma’lumot ularni ajratmaydi."
)
SHOCK_SHAPE = ("unit", "start_day", "end_day", "product_keys", "regions", "channel")
UNIT_ORDER = ("percent_change", "percentage_points", "count", "absolute")
POST_EVENT_DAYS = 14  # simulated days after the event's end, so the path's settling is visible
REPLICATES = 40  # the fewest replicates whose band run_paths labels «95% oraliq»
# Drivers whose observed change over the event the price explanation reports (details.driver_event_change_pct).
OBSERVED_DRIVERS = ("usd_uzs", "wholesale_price")


# ------------------------------------------------------------------------------------------------------ pure parts


@dataclass(frozen=True)
class ObservedPath:
    base_date: date
    points: tuple[tuple[int, float], ...]  # (day offset from base, cumulative % change from the base price)


def observed_path(base_date: date, prices: Sequence[tuple[date, float]]) -> ObservedPath:
    """Cumulative % change of each observation from the base date's price (no interpolation)."""
    base = next((p for d, p in prices if d == base_date), None)
    if base is None or base <= 0:
        raise ValueError("the base date has no positive price")
    points = tuple(
        ((d - base_date).days, 100.0 * (p / base - 1.0))
        for d, p in sorted(prices)
        if d >= base_date and p > 0
    )
    return ObservedPath(base_date, points)


def spec_mismatch(issued: ScenarioSpecV1, run_spec: ScenarioSpecV1, mechanisms: set[str]) -> str | None:
    """None when the run's spec equals the issued one except for shock values (and the name), and its shocks target
    issued mechanisms with the issued shape (a baseline run has no shock); otherwise the reason."""
    skip = {"name", "shocks"}
    a = issued.model_dump(mode="json", exclude=skip)
    b = run_spec.model_dump(mode="json", exclude=skip)
    changed = sorted(k for k in a if a[k] != b.get(k))
    if changed:
        return f"senariy sozlamalari berilgan senariydan farq qiladi: {', '.join(changed)}"
    shapes = {s.target: {k: getattr(s, k) for k in SHOCK_SHAPE} for s in issued.shocks}
    for shock in run_spec.shocks:
        if shock.target not in mechanisms or shock.target not in shapes:
            return f"«{shock.target}» shoki bu hodisa uchun berilmagan"
        if {k: getattr(shock, k) for k in SHOCK_SHAPE} != shapes[shock.target]:
            return f"«{shock.target}» shokining shakli (birlik, kunlar, mahsulot, kanal) o‘zgartirilgan"
    return None


def _at(points: Sequence[tuple[int, float]], day: int) -> float | None:
    """The simulated cumulative change on `day`: the last stored point not after it (paths are daily)."""
    best: float | None = None
    for d, value in points:
        if d > day:
            break
        best = value
    return best


def _half_day(points: Sequence[tuple[int, float]]) -> int | None:
    """First day on which the path reaches half of its final change (None for a flat path)."""
    if not points:
        return None
    end = points[-1][1]
    if abs(end) < 1e-9:
        return None
    return next((d for d, v in points if (v / end) >= 0.5), None)


def _rmse(pairs: Sequence[tuple[float, float]]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in pairs) / len(pairs))


def _paths_close(a: list[float | None], b: list[float | None], tolerance_pp: float) -> bool:
    pairs = [(x, y) for x, y in zip(a, b, strict=True) if x is not None and y is not None]
    return bool(pairs) and _rmse(pairs) <= tolerance_pp


def compare(
    observed: ObservedPath, paths: Sequence[SimulatedPath], tolerance_pp: float
) -> tuple[list[MechanismFit], list[list[str]], bool]:
    """Fits of every path to the observed one, the groups of mechanisms the observed path cannot tell apart (paths
    within tolerance of the observation and of each other), and whether identification is limited (such a group
    exists, or the no-shock baseline already reproduces the movement)."""
    fits: list[MechanismFit] = []
    aligned: dict[str, list[float | None]] = {}  # by run id: two runs may share a mechanism (edited values)
    mechanism = {p.run_id: p.mechanism for p in paths}
    obs_half = _half_day(observed.points)
    for path in paths:
        values = [_at(path.points, d) for d, _ in observed.points]
        aligned[path.run_id] = values
        # day 0 is 0 against 0 by construction: it would only dilute the error
        pairs = [(v, o) for v, (d, o) in zip(values, observed.points, strict=True) if v is not None and d > 0]
        if not pairs:
            continue
        rmse = _rmse(pairs)
        end_diff = pairs[-1][0] - pairs[-1][1]
        sim_half = _half_day(
            [(d, v) for v, (d, _) in zip(values, observed.points, strict=True) if v is not None]
        )
        fits.append(
            MechanismFit(
                mechanism=path.mechanism,
                run_id=path.run_id,
                rmse_pp=round(rmse, 6),
                end_change_diff_pp=round(end_diff, 6),
                timing_diff_days=None if sim_half is None or obs_half is None else sim_half - obs_half,
                within_tolerance=rmse <= tolerance_pp and abs(end_diff) <= tolerance_pp,
            )
        )
    close = sorted({f.run_id for f in fits if f.within_tolerance})
    groups: list[list[str]] = []
    seen: set[str] = set()
    for start in close:
        if start in seen:
            continue
        runs, stack = [], [start]
        while stack:
            r = stack.pop()
            if r in seen:
                continue
            seen.add(r)
            runs.append(r)
            stack.extend(
                o for o in close if o not in seen and _paths_close(aligned[r], aligned[o], tolerance_pp)
            )
        names = sorted({mechanism[r] for r in runs})
        if len(names) > 1 and names not in groups:  # runs of one mechanism are not an equivalence
            groups.append(names)
    baseline_fits = any(f.within_tolerance and f.mechanism == "baseline" for f in fits)
    return fits, groups, bool(groups) or baseline_fits


def mechanism_of(shock_targets: Sequence[str]) -> str:
    return "+".join(sorted(shock_targets)) if shock_targets else "baseline"


# ------------------------------------------------------------------------------------------------------ issue a spec


def _model_evidence(conn: Connection, evaluation: Any) -> tuple[str | None, dict[str, Any]]:
    """The evaluation's model-estimate evidence id and the stored explanation's factor details by factor."""
    ids = {
        link.evidence_id
        for link in [
            *evaluation.supporting_evidence,
            *evaluation.contradicting_evidence,
            *evaluation.consistent_evidence,
            *evaluation.unresolved_evidence,
        ]
    }
    evidence_id = next(
        (
            e.evidence_id
            for e in store.evidence_of(conn, UUID(evaluation.run_id))
            if e.evidence_id in ids and e.kind == "model_estimate"
        ),
        None,
    )
    model = evaluation.model_reference
    if model is None or model.kind != "price_explanation" or not model.id:
        return evidence_id, {}
    F = ana.explanation_factors
    rows = conn.execute(select(F.c.factor, F.c.details).where(F.c.run_id == UUID(model.id)))
    return evidence_id, {str(r.factor): dict(r.details or {}) for r in rows}


def _market_size(conn: Connection, event: MarketEvent) -> int:
    """Distinct sellers of the event's product and price type in its dataset over the event window (the snapshot)."""
    con = open_snapshot(event.snapshot_id, service._snapshot_path(conn, event.snapshot_id))
    try:
        found = con.execute(
            "SELECT count(DISTINCT entity_id) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
            " AND price_type = ? AND eligible AND obs_date BETWEEN ? AND ?",
            [
                event.source_dataset_ids[0],
                event.product_key,
                event.price_type,
                event.baseline_period.start,
                event.observation_end,
            ],
        ).fetchone()
    finally:
        con.close()
    return int(found[0]) if found else 0


def issue_spec(conn: Connection, actor: Actor, evaluation_id: str) -> CounterfactualSpec:
    row = service._evaluation(conn, actor, evaluation_id, "edit")
    evaluation = store.evaluation_out(row, {})
    version = load_registry().version(evaluation.hypothesis_id, evaluation.hypothesis_version)
    mechanism = version.counterfactual_mechanism
    if mechanism is None:
        raise UnprocessableData(
            f"{evaluation.hypothesis_id} mexanizmini simulyator takrorlay olmaydi: kontrfaktual senariy yo‘q.",
            code="counterfactual_not_available",
        )
    ev = service._event(conn, row["case_id"], row["event_id"])
    event = store.event_out(ev)
    base = event.baseline_period.start
    start_day = (event.observation_start - base).days
    end_day = (event.observation_end - base).days
    horizon = min(1095, max(7, end_day + 1 + POST_EVENT_DAYS))
    rule = RULES[mechanism]
    unit = next(u for u in UNIT_ORDER if u in rule.units)
    channel = rule.channels[0] if rule.channel_required else None
    evidence_id, factors = _model_evidence(conn, evaluation)
    driver = factors.get(mechanism, {}).get("driver_event_change_pct")
    assumptions: list[AssumptionOut] = []
    low, high = value_range(mechanism, unit)
    in_range = driver is not None and low <= float(driver) <= high
    if mechanism in OBSERVED_DRIVERS and unit == "percent_change" and in_range and evidence_id is not None:
        value: float | None = round(float(driver), 4)
        assumptions.append(
            AssumptionOut(
                path="shocks[0].value",
                value=value,
                source="observed",
                evidence_id=evidence_id,
                note_uz=f"Omilning hodisa davridagi kuzatilgan o‘zgarishi ({factors[mechanism].get('label_uz', mechanism)}).",
            )
        )
        note = f"Kuzatilgan: {value:+.2f}% hodisa davrida ({event.source_dataset_ids[0]})."
    else:
        # A shock needs a value: 0 is no shock until the analyst states one (never presented as observed).
        value = 0.0
        assumptions.append(
            AssumptionOut(
                path="shocks[0].value",
                value=0.0,
                source="assumption",
                evidence_id=None,
                note_uz=(
                    f"Kuzatilgan qiymat simulyator oralig‘idan tashqarida ({float(driver):+.2f}%; [{low:g}; {high:g}]): "
                    "0 — shok yo‘q; qiymatni tahlilchi kiritadi."
                    if driver is not None and not in_range
                    else f"Dalil bilan bog‘langan kuzatilgan qiymat yo‘q: 0 — shok yo‘q; qiymatni tahlilchi kiritadi "
                    f"({rule.units[unit]})."
                ),
            )
        )
        note = "Qiymat kuzatilmagan: 0 — tahlilchi farazini kiritadi."
    sellers = _market_size(conn, event)
    owners = min(2000, max(2, sellers))
    assumptions += [
        AssumptionOut(
            path="population.owners",
            value=owners,
            source="observed" if sellers >= 2 else "assumption",
            evidence_id=None,
            note_uz=f"Hodisa oynasida shu mahsulot va narx turidagi sotuvchilar soni: {sellers}.",
        ),
        AssumptionOut(
            path="start_date",
            value=base.isoformat(),
            source="observed",
            evidence_id=None,
            note_uz="Simulyatsiyaning 0-kuni — hodisaning bazaviy kuzatuvi.",
        ),
        AssumptionOut(
            path="shocks[0].start_day",
            value=start_day,
            source="observed",
            evidence_id=None,
            note_uz=f"Shok hodisa oynasida: {start_day}–{end_day}-kunlar.",
        ),
        AssumptionOut(
            path="parameter_set_id",
            value=None,
            source="assumption",
            evidence_id=None,
            note_uz="Simulyatsiyaning faol parametrlar to‘plami; xulq parametrlari kuzatilmagan.",
        ),
    ]
    if channel is not None:
        assumptions.append(
            AssumptionOut(
                path="shocks[0].channel",
                value=channel,
                source="assumption",
                evidence_id=None,
                note_uz=f"Omil modelga «{channel}» kanali orqali kiradi.",
            )
        )
    spec = ScenarioSpecV1(
        name=f"Kontrfaktual {evaluation.hypothesis_id}: {event.product_label}"[:160],
        products=[event.product_key],
        start_date=base,
        horizon_days=horizon,
        population=PopulationSpec(owners=owners),
        shocks=[
            ShockSpec(
                target=mechanism,
                unit=cast(ShockUnit, unit),
                value=value,
                start_day=start_day,
                end_day=end_day,
                product_keys=[event.product_key],
                channel=channel,  # type: ignore[arg-type]  # simulation's inline Literal has no alias
                note=note[:400],
            )
        ],
        replicates=REPLICATES,
    )
    stored = spec.model_dump(mode="json")
    spec_id = uuid7()
    sha = sim_results.spec_sha256(stored)
    conn.execute(
        hyp.counterfactual_specs.insert().values(
            id=spec_id,
            evaluation_id=row["id"],
            case_id=row["case_id"],
            event_id=row["event_id"],
            mechanism=mechanism,
            spec=stored,
            spec_sha256=sha,
            created_by=actor.user_id,
            created_at=utcnow(),
        )
    )
    api.record_event(
        conn,
        actor,
        row["case_id"],
        "hypothesis.counterfactual_issued",
        {"spec_id": spec_id, "evaluation_id": row["id"], "mechanism": mechanism},
    )
    return CounterfactualSpec(
        spec_id=str(spec_id),
        evaluation_id=str(row["id"]),
        hypothesis_id=evaluation.hypothesis_id,
        mechanism=mechanism,
        spec=spec,
        spec_sha256=sha,
        assumptions=assumptions,
        identification_note_uz=IDENTIFICATION_NOTE_UZ,
    )


# ------------------------------------------------------------------------------------------------------ compare


def _observed_prices(conn: Connection, ev: RowMapping, event: MarketEvent) -> list[tuple[date, float]]:
    """The event's own observation set, one value per date (the median across its enterprises)."""
    ids = store.event_observation_ids(conn, ev["id"])
    con = open_snapshot(event.snapshot_id, service._snapshot_path(conn, event.snapshot_id))
    try:
        rows = con.execute(
            "SELECT obs_date, price FROM obs.price_observations WHERE observation_id IN (SELECT unnest(?))",
            [list(ids)],
        ).fetchall()
    finally:
        con.close()
    by_date: dict[date, list[float]] = {}
    for d, p in rows:
        by_date.setdefault(d, []).append(float(p))
    return [(d, statistics.median(v)) for d, v in sorted(by_date.items())]


def _paths(conn: Connection, run_id: str, product: str) -> Any:
    try:
        key = UUID(run_id)
    except ValueError:
        raise NotFound("Simulyatsiya hisobi topilmadi.", code="simulation_run_not_found") from None
    try:
        return sim_results.run_paths(conn, key, product_keys=[product], freq="day")
    except ApiError as exc:
        if exc.status == 404:
            raise NotFound("Simulyatsiya hisobi topilmadi.", code="simulation_run_not_found") from None
        raise


def compare_runs(
    conn: Connection, actor: Actor, evaluation_id: str, req: CounterfactualCompareRequest
) -> CounterfactualComparison:
    if not actor.can(SIMULATION_READ):  # the runs' paths are shown under the simulation's own read permission
        raise Forbidden(
            "Bu amal uchun ruxsatingiz yo‘q.", code="permission_denied", extra={"permission": SIMULATION_READ}
        )
    row = service._evaluation(conn, actor, evaluation_id, "edit")
    ev = service._event(conn, row["case_id"], row["event_id"])
    event = store.event_out(ev)
    C = hyp.counterfactual_specs
    issued = [
        (r.id, r.mechanism, ScenarioSpecV1.model_validate(r.spec))
        for r in conn.execute(
            select(C).where(C.c.event_id == row["event_id"]).order_by(C.c.created_at, C.c.id)
        )
    ]
    if not issued:
        raise NotFound(
            "Bu voqea uchun kontrfaktual senariy berilmagan: avval senariyni oling.",
            code="counterfactual_spec_not_found",
        )
    mechanisms = {m for _, m, _ in issued}
    product = req.product_key or event.product_key
    if product != event.product_key:
        raise UnprocessableData(
            f"Taqqoslash faqat voqea mahsuloti bo‘yicha: {event.product_key}.", code="unknown_product_key"
        )
    identity: dict[str, set[str]] = {"parameter_set_id": set(), "engine_version": set(), "seed": set()}
    paths: list[SimulatedPath] = []
    used: list[UUID] = []
    notes: list[str] = []
    for run_id in dict.fromkeys(req.run_ids):
        run = _paths(conn, run_id, product)
        reasons = [spec_mismatch(spec, run.spec, mechanisms) for _, _, spec in issued]
        match = next((issued[i] for i, r in enumerate(reasons) if r is None), None)
        if match is None:
            raise UnprocessableData(
                f"Simulyatsiya {run_id} bu voqea uchun berilgan senariyga mos emas: {reasons[0]}.",
                code="counterfactual_spec_mismatch",
                extra={"run_id": run_id},
            )
        stored = sim_runs.get_scenario_row(conn, UUID(str(run.scenario_id)))["spec"]
        if stored.get("evaluation"):
            # Hidden evaluation mechanisms change the population and the path but not the spec run_paths returns.
            raise UnprocessableData(
                f"Simulyatsiya {run_id} senariysida qo‘shimcha baholash mexanizmlari bor: kontrfaktual emas.",
                code="counterfactual_spec_mismatch",
                extra={"run_id": run_id},
            )
        for k, seen_values in identity.items():
            seen_values.add(str(getattr(run, k)))
        used.append(match[0])
        start = run.spec.start_date
        points = [p for p in run.paths if p.product_key == product and p.change_pct is not None]
        if not points:
            raise UnprocessableData(
                f"Simulyatsiya {run_id} da {product} yo‘li yo‘q.",
                code="counterfactual_spec_mismatch",
                extra={"run_id": run_id},
            )
        paths.append(
            SimulatedPath(
                # a baseline run shares its scenario's spec but runs without the shocks
                mechanism="baseline"
                if run.role == "baseline"
                else mechanism_of([s.target for s in run.spec.shocks]),
                run_id=str(run.run_id),
                scenario_id=str(run.scenario_id),
                role=run.role,
                spec_sha256=run.spec_sha256,
                artifact_sha256=run.artifact_sha256,
                points=[((p.period - start).days, float(p.change_pct)) for p in points],
                low=[float(p.change_pct_lo) for p in points]
                if all(p.change_pct_lo is not None for p in points)
                else None,
                high=[float(p.change_pct_hi) for p in points]
                if all(p.change_pct_hi is not None for p in points)
                else None,
                interval_label=run.interval_label,
            )
        )
        notes += [n for n in run.notes if n not in notes]
    differing = sorted(k for k, values in identity.items() if len(values) > 1)
    if differing:
        raise UnprocessableData(
            "Taqqoslanadigan runlar bir xil sharoitda bo‘lsin (farq: " + ", ".join(differing) + ").",
            code="counterfactual_spec_mismatch",
        )
    observed = observed_path(event.baseline_period.start, _observed_prices(conn, ev, event))
    fits, groups, limited = compare(observed, paths, req.tolerance_pp)
    if not fits:
        verdict = "Kuzatilgan va simulyatsiya yo‘llarida umumiy kun yo‘q: taqqoslab bo‘lmaydi."
    elif limited:
        verdict = "Kuzatilgan yo‘l bir nechta mexanizmni (yoki shoksiz holatni) ajratmaydi."
    elif any(f.within_tolerance for f in fits):
        verdict = "Bitta mexanizm kuzatilgan yo‘lni chegarada takrorlaydi: bu yetarlilik, sabab emas."
    else:
        verdict = "Hech bir simulyatsiya kuzatilgan yo‘lni chegarada takrorlamaydi."
    comparison_id = uuid7()
    created_at = utcnow()
    spec_ids = sorted({str(i) for i in used})
    out = CounterfactualComparison(
        comparison_id=str(comparison_id),
        evaluation_id=str(row["id"]),
        observed_event_id=str(ev["id"]),
        base_date=observed.base_date,
        observed=list(observed.points),
        spec_ids=spec_ids,
        paths=paths,
        fits=fits,
        equivalent_groups=groups,
        identification_limited=limited,
        note_uz=" ".join([verdict, IDENTIFICATION_NOTE_UZ, *notes]),
        created_at=created_at,
    )
    conn.execute(
        hyp.counterfactual_comparisons.insert().values(
            id=comparison_id,
            evaluation_id=row["id"],
            case_id=row["case_id"],
            spec_ids=spec_ids,
            run_ids=[p.run_id for p in paths],
            body=out.model_dump(mode="json"),
            created_by=actor.user_id,
            created_at=created_at,
        )
    )
    api.record_event(
        conn,
        actor,
        row["case_id"],
        "hypothesis.counterfactual_compared",
        {"comparison_id": comparison_id, "evaluation_id": row["id"], "runs": len(paths), "limited": limited},
    )
    return out
