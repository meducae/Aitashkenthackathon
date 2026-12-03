"""Market event normalization (directive 07). A signal, an episode or an analyst interval becomes one MarketEvent over
one series: dataset × product key × price type × entities (or the market median of those entities). The movement is
R = 100 (P_end / P_start − 1) between the last observation before the window and the last one inside it; nothing is
interpolated. The full observation set is returned with its hash, so the event stays traceable to source rows."""

from __future__ import annotations

import json
import re
import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, cast

from xray.contracts.hypotheses import (
    PRICE_CLASS_OF_TYPE,
    BaselinePeriod,
    DatasetVersion,
    DateRange,
    EvaluationMode,
    EventOriginRef,
    EventSourceFile,
    EventType,
    GeographicMarket,
    MarketEvent,
    MarketType,
    ObservationCoverage,
    ObservationFrequency,
    OwnerVerification,
    PriceClass,
    RegistryEntryRef,
)
from xray.core.errors import UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.hypotheses.canonical import sha256_of
from xray.modules.screening.stats.obs_series import (
    AGGREGATE_ENTITY_TYPES,
    OBSERVED_FAMILY,
    entities,
    grid_for,
    require_dataset,
)
from xray.warehouse.asof import available_from

MAX_ENTITY_LIST = 50
# The event window and the baseline's lead before it, each at most a year (security review): bounds the rows read and
# the stored observation set. A baseline further back is not a baseline of this event.
MAX_EVENT_DAYS = 366
MARKET_ID = re.compile(r"^(exchange:[a-z0-9_]+|district:[a-z_]+:[0-9]{7}|region:[a-z_]+:[0-9]{4})$")
NOT_A_MARKET_UZ = (
    "Geografik bozor aniqlanmagan: tuman yoki viloyat bozor deb hisoblanmaydi; hudud faqat "
    "o‘rtacha narx qamragan joyni bildiradi."
)


@dataclass
class ResolvedSource:
    """What to normalize, after the origin (signal, episode, interval) was resolved by its owner's service."""

    origin: EventOriginRef
    event_type: str
    dataset_id: str
    product_key: str
    price_type: str | None
    entity_ids: list[str]
    observation_start: date
    observation_end: date
    baseline_start: date | None = None
    mode: str = "observed"
    market_id: str | None = None
    detector_version: str | None = None
    detection_configuration: dict[str, Any] = field(default_factory=dict)
    note: str | None = None


@dataclass
class NormalizedEvent:
    event: MarketEvent
    observation_ids: list[str]  # the full set, sorted
    available_from: date  # when the event's last observation became available (default as_of)


def _mode_check(provenance: str, mode: str) -> None:
    if provenance == Provenance.synthetic_evaluation.value and mode != "synthetic_evaluation":
        raise UnprocessableData(
            "Sintetik baholash ma’lumoti faqat synthetic_evaluation rejimida va sintetik ish ichida tahlil qilinadi.",
            code="mixed_data_class",
        )
    if provenance == Provenance.simulation_output.value and mode != "simulation":
        raise UnprocessableData(
            "Simulyatsiya natijasi faqat simulation rejimida tahlil qilinadi.", code="mixed_data_class"
        )
    if provenance in OBSERVED_FAMILY and mode != "observed":
        raise UnprocessableData(
            f"Kuzatilgan ma’lumot ({provenance}) {mode} rejimida tahlil qilinmaydi.", code="mixed_data_class"
        )


def _price_type(con: Any, src: ResolvedSource) -> str:
    rows = con.execute(
        "SELECT DISTINCT price_type FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? AND eligible"
        " ORDER BY 1",
        [src.dataset_id, src.product_key],
    ).fetchall()
    types = [str(r[0]) for r in rows]
    if not types:
        raise UnprocessableData(
            f"«{src.product_key}» mahsulot kaliti «{src.dataset_id}» to‘plamida kuzatilmagan.",
            code="unknown_product_key",
            extra={"product_key": src.product_key},
        )
    if src.price_type is not None:
        if src.price_type not in types:
            raise UnprocessableData(
                f"«{src.price_type}» narx turi bu qatorda yo‘q.",
                code="price_type_required",
                extra={"price_types": ", ".join(types)},
            )
        return src.price_type
    if len(types) > 1:
        raise UnprocessableData(
            "Qatorda bir nechta narx turi bor; price_type ni tanlang (turlar hech qachon aralashtirilmaydi).",
            code="price_type_required",
            extra={"price_types": ", ".join(types)},
        )
    return types[0]


def _median_decimal(values: list[Decimal]) -> Decimal:
    return Decimal(statistics.median(values)).quantize(Decimal("0.0001"))


def _gaps(grid: Any, observed: list[date], start: date, end: date) -> tuple[int | None, list[DateRange]]:
    expected = grid.expected_periods(start, end)
    idx = grid.index(observed).tolist()
    gaps: list[DateRange] = []
    for (a, ia), (b, ib) in zip(
        zip(observed, idx, strict=True), zip(observed[1:], idx[1:], strict=True), strict=False
    ):
        if ia >= 0 and ib >= 0 and ib - ia > 1:
            gaps.append(DateRange(start=a, end=b))
    return expected, gaps


def normalize(
    ctx: Any,
    src: ResolvedSource,
    *,
    event_id: str,
    case_id: str | None,
    publication_lag_days: int | None = None,
    publication_basis: str | None = None,
    publication_lag_kind: str | None = None,
) -> NormalizedEvent:
    con = ctx.duck()
    if src.observation_start > src.observation_end:
        raise UnprocessableData("observation_start observation_end dan keyin.", code="invalid_event_window")
    lead_from = src.baseline_start or src.observation_start
    if (src.observation_end - src.observation_start).days > MAX_EVENT_DAYS or (
        src.observation_start - lead_from
    ).days > MAX_EVENT_DAYS:
        raise UnprocessableData(
            f"Hodisa oynasi va bazaviy sana undan oldin {MAX_EVENT_DAYS} kundan oshmasin: oraliqni toraytiring.",
            code="invalid_event_window",
            extra={"max_days": MAX_EVENT_DAYS},
        )
    info = require_dataset(con, src.dataset_id)
    _mode_check(info.provenance, src.mode)
    price_type = _price_type(con, src)
    known = entities(con, src.dataset_id)
    unknown = [e for e in src.entity_ids if e not in known]
    if unknown:
        raise UnprocessableData(
            f"Birliklar to‘plamda yo‘q: {', '.join(unknown[:5])}.",
            code="event_untraceable",
            extra={"entity_ids": unknown},
        )
    floor = lead_from - timedelta(days=MAX_EVENT_DAYS)
    entity_sql, params = "", [src.dataset_id, src.product_key, price_type, floor, src.observation_end]
    if src.entity_ids:
        entity_sql = f" AND entity_id IN ({', '.join('?' for _ in src.entity_ids)})"
        params.extend(src.entity_ids)
    rows = con.execute(
        "SELECT observation_id, obs_date, entity_id, price, freq, market_type, unit, price_unit_label, currency,"
        " spec_label, product_id, data_class, _file_id, reliability_state, region_id, district"
        " FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? AND price_type = ? AND eligible"
        f" AND obs_date >= ? AND obs_date <= ?{entity_sql} ORDER BY obs_date, entity_id, observation_id",
        params,
    ).fetchall()
    before = [r for r in rows if r[1] < src.observation_start]
    if src.baseline_start is not None:
        before = [r for r in before if r[1] <= src.baseline_start]
    inside = [r for r in rows if src.observation_start <= r[1] <= src.observation_end]
    window = f"{info.coverage_start} – {info.coverage_end}"
    if not before:
        raise UnprocessableData(
            f"Hodisadan oldin kuzatuv yo‘q (to‘plam qamrovi: {window}): boshlang‘ich nuqta aniqlanmaydi.",
            code="event_untraceable",
        )
    if not inside:
        raise UnprocessableData(
            f"Hodisa oralig‘ida kuzatuv yo‘q (to‘plam qamrovi: {window}).", code="event_untraceable"
        )
    base_date, end_date = before[-1][1], inside[-1][1]
    used = [r for r in rows if base_date <= r[1] <= end_date]
    freqs = sorted({str(r[4]) for r in used})
    if len(freqs) != 1:
        raise UnprocessableData(
            f"Qatorda bir nechta kuzatuv chastotasi bor ({', '.join(freqs)}): bitta qator tanlang.",
            code="event_untraceable",
        )
    freq = freqs[0]
    p_before = _median_decimal([Decimal(r[3]) for r in used if r[1] == base_date])
    p_after = _median_decimal([Decimal(r[3]) for r in used if r[1] == end_date])
    if p_before <= 0:
        raise UnprocessableData("Boshlang‘ich narx musbat emas.", code="event_untraceable")
    change = float(Decimal(100) * (p_after / p_before - 1))

    ids = sorted(str(r[0]) for r in used)
    entity_ids = sorted({str(r[2]) for r in used})
    infos = [known[e] for e in entity_ids if e in known]
    verified = [i for i in infos if i.owner_verified and i.owner_id]
    if infos and all(i.entity_type in AGGREGATE_ENTITY_TYPES for i in infos):
        verification = "aggregate"
    elif infos and len(verified) == len(infos):
        verification = "verified"
    elif verified:
        verification = "partly_verified"
    else:
        verification = "not_verified"

    product_id = str(used[0][10])
    product = con.execute(
        "SELECT label_uz, spec, unit, price_unit_label, comparability_notes FROM norm.product_keys WHERE product_key = ?",
        [src.product_key],
    ).fetchone()
    name = con.execute("SELECT name_uz FROM norm.products WHERE product_id = ?", [product_id]).fetchone()
    spec_labels = sorted({str(r[9]) for r in used})
    specification: dict[str, Any] = {"spec_labels": spec_labels}
    if product is not None:
        spec = json.loads(product[1]) if isinstance(product[1], str) else product[1]
        specification.update({"spec": spec, "unit": product[2], "price_unit_label": product[3]})
    label = str(product[0]) if product is not None else (str(name[0]) if name else src.product_key)
    entries = [
        RegistryEntryRef(
            registry_id=str(r[0]),
            entry_id=str(r[1]),
            position=str(r[2]),
            official_name=str(r[3]),
            entry_status=str(r[4]),
            document_version_id=str(r[5]),
        )
        for r in con.execute(
            "SELECT registry_id, entry_id, position, official_name, entry_status, document_version_id"
            " FROM obs.monitored_products WHERE product_id = ? ORDER BY 1, 2",
            [product_id],
        ).fetchall()
    ]

    market_types = [str(r[5]) for r in used]
    market_type = max(sorted(set(market_types)), key=market_types.count)
    regions = sorted({str(r[14]) for r in used if r[14]})
    districts = sorted({str(r[15]) for r in used if r[15]})
    market_id = src.market_id
    if market_id is not None and not MARKET_ID.match(market_id):
        raise UnprocessableData(f"market_id formati noto‘g‘ri: {market_id}.", code="invalid_event_window")
    if market_id is None and market_type == "exchange":
        market_id = f"exchange:{re.sub(r'[^a-z0-9_]', '_', src.dataset_id.lower())}"
    if market_id is None and len(infos) == 1 and infos[0].is_aggregate and infos[0].region_id:
        code = infos[0].entity_id.rsplit(":", 1)[-1]
        if code.isdigit() and len(code) in (4, 7):
            kind = "district" if len(code) == 7 else "region"
            market_id = f"{kind}:{infos[0].region_id}:{code}"
    definition = (
        "Birja maydonchasi: shu birjadagi savdo."
        if market_type == "exchange" and market_id
        else NOT_A_MARKET_UZ
    )
    geography = GeographicMarket(
        market_id=market_id,
        region_id=regions[0] if len(regions) == 1 else None,
        district=districts[0] if len(districts) == 1 else None,
        definition_uz=definition,
    )

    grid = grid_for(con, info, freq)
    observed_dates = sorted({r[1] for r in used})
    expected, gaps = _gaps(grid, observed_dates, base_date, end_date)
    coverage = ObservationCoverage(
        observed=len(observed_dates),
        expected=expected,
        missing=None if expected is None else max(expected - len(observed_dates), 0),
        calendar_id=info.calendar_id,
        calendar_basis=grid.basis,
        gaps=gaps,
    )
    file_ids = sorted({str(r[12]) for r in used})
    files = [
        EventSourceFile(file_id=str(f[0]), name=str(f[1]), sha256=str(f[2]))
        for f in con.execute(
            f"SELECT file_id, name, sha256 FROM meta.source_files WHERE file_id IN ({', '.join('?' for _ in file_ids)})"
            " ORDER BY 1",
            file_ids,
        ).fetchall()
        if re.fullmatch(r"[0-9a-f]{64}", str(f[2]))
    ]
    data_class = Provenance(info.provenance)
    version = DatasetVersion(
        dataset_id=info.dataset_id,
        data_class=data_class,
        snapshot_id=ctx.snapshot_id,
        source_files=files,
        publication_lag_days=publication_lag_days,
        publication_basis=publication_basis,
    )
    limited = [r for r in used if str(r[13]) != "accepted"]
    notes = [f"{len(limited)} ta kuzatuv holati «accepted» emas."] if limited else []
    if len(files) < len(file_ids):
        notes.append("Ba’zi manba fayllarining sha256 qiymati yo‘q yoki noto‘g‘ri.")
    labels = {e: known[e].display_label for e in entity_ids if e in known}
    event = MarketEvent(
        event_id=event_id,
        case_id=case_id,
        event_type=cast(EventType, src.event_type),
        source=src.origin,
        mode=cast(EvaluationMode, src.mode),
        product_id=product_id,
        product_key=src.product_key,
        product_label=label,
        product_specification=specification,
        regulatory_entries=entries,
        market_type=cast(MarketType, market_type),
        price_type=price_type,
        price_class=cast(PriceClass, PRICE_CLASS_OF_TYPE.get(price_type, "aggregate")),
        currency=str(used[0][8]),
        unit=str(used[0][6]),
        price_unit_label=str(used[0][7]),
        enterprise_ids=entity_ids[:MAX_ENTITY_LIST],
        enterprise_labels=[labels.get(e, e) for e in entity_ids[:MAX_ENTITY_LIST]],
        independent_owner_ids=sorted({str(i.owner_id) for i in verified}),
        owner_verification=cast(OwnerVerification, verification),
        geographic_market=geography,
        observation_start=src.observation_start,
        observation_end=src.observation_end,
        duration_days=(src.observation_end - src.observation_start).days + 1,
        baseline_period=BaselinePeriod(
            start=base_date, end=base_date, definition_uz="hodisa oynasidan oldingi oxirgi kuzatuv sanasi"
        ),
        observation_frequency=cast(ObservationFrequency, freq),
        price_before=p_before,
        price_after=p_after,
        absolute_change=p_after - p_before,
        percentage_change=round(change, 6),
        source_dataset_ids=[info.dataset_id],
        source_dataset_versions=[version],
        source_observation_ids=ids[:500],
        source_observation_count=len(ids),
        source_observation_set_sha256=sha256_of(ids),
        data_origin=data_class,
        data_quality_status="passed_with_limitations" if notes else "passed",
        data_quality_notes=notes,
        observation_coverage=coverage,
        detector_version=src.detector_version,
        detection_configuration=src.detection_configuration,
        snapshot_id=ctx.snapshot_id,
        note=src.note,
    )
    availability = available_from(end_date, freq, publication_lag_days, publication_lag_kind or "unknown")
    return NormalizedEvent(event, ids, availability.available_from)


def event_canonical(event: MarketEvent) -> dict[str, Any]:
    """The event content that enters result hashes: no event or case id, no snapshot the event was normalized on, no
    people or timestamps. The source's own references (signal, episode, screening run and the snapshot it ran on)
    identify the input and stay: the same finding from another screening run is another input."""
    body = event.model_dump(
        mode="json",
        exclude={"event_id", "case_id", "snapshot_id", "created_by", "created_at", "note", "demo"},
    )  # demo is a label of the dataset (already named), not an input: hashes stay as before it existed
    for version in body["source_dataset_versions"]:
        version.pop("snapshot_id", None)
    return body
