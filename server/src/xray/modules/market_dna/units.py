"""The units of a dataset with their own price rows: the entry list of the decision history (directive 06 frame 4).

One row per non-aggregate entity of the current snapshot, with its price types, rows, products and observed period.
District, city and region averages are left out and counted: a store's policy is never built from them."""

from __future__ import annotations

from typing import Any, cast

from xray.contracts.analytics import AnalyticsContext
from xray.contracts.results import AnalyticResult, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.errors import UnprocessableData
from xray.core.schemas import OBSERVED_FAMILY, Eligibility, Provenance
from xray.modules.market_dna.history import NOT_ASSESSED_UZ, snapshot_built, staleness
from xray.modules.screening.stats.common import column, fact, now_utc, source_ref, table
from xray.modules.screening.stats.methods import DNA
from xray.modules.screening.stats.obs_series import (
    FREQ_RANK,
    POSTED_PRICE_TYPES,
    entities,
    output_context,
    require_dataset,
)

KIND = "market_dna.units"
RANK_FREQ = {rank: freq for freq, rank in FREQ_RANK.items()}


def _finest(rank: object) -> str:
    """The finest frequency of a unit's rows (day before week before month)."""
    return RANK_FREQ[int(cast(int, rank))]


def units(ctx: AnalyticsContext, dataset_id: str, product_key: str | None) -> AnalyticResult:
    con = ctx.duck()
    info = require_dataset(con, dataset_id)
    context = output_context(con, info, ctx.snapshot_id, [info.provenance]).model_copy(
        update={"provenance": Provenance(info.provenance)}  # observed rows keep the dataset's own class
    )
    clauses = ["dataset_id = ?", "eligible", "price_value > 0"]
    params: list[Any] = [dataset_id]
    if product_key is not None:
        clauses.append("product_key = ?")
        params.append(product_key)
    posted = ", ".join(f"'{t}'" for t in sorted(POSTED_PRICE_TYPES))
    rows = con.execute(
        "SELECT entity_id, string_agg(DISTINCT price_type, ', ' ORDER BY price_type), count(*),"
        f" count(DISTINCT product_key), min(obs_date), max(obs_date), bool_or(price_type IN ({posted})),"
        " min(CASE freq WHEN 'day' THEN 0 WHEN 'week' THEN 1 WHEN 'month' THEN 2 END)"
        f" FROM obs.price_observations WHERE {' AND '.join(clauses)} GROUP BY 1 ORDER BY 1",
        params,
    ).fetchall()
    if product_key is not None and not rows:
        known_key = con.execute(
            "SELECT count(*) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?",
            [dataset_id, product_key],
        ).fetchone()
        if not known_key or not known_key[0]:
            raise UnprocessableData(
                f"«{product_key}» mahsuloti «{dataset_id}» to‘plamida yo‘q.",
                code="unknown_product_key",
                extra={"product_key": product_key},
            )
    known = entities(con, dataset_id)
    built = snapshot_built(con)
    out_rows: list[list[Any]] = []
    aggregates = 0
    # Owners are named for observed sources only: sample and simulated sellers appear as codes alone.
    show_owner = info.provenance in OBSERVED_FAMILY
    for r in rows:
        entity = known.get(str(r[0]))
        if entity is None:
            continue
        if entity.is_aggregate:
            aggregates += 1
            continue
        out_rows.append(
            [
                entity.entity_id,
                entity.display_label,
                entity.entity_type,
                entity.owner_id if entity.owner_verified and show_owner else None,
                entity.region_id,
                entity.district,
                r[1],
                bool(r[6]),
                int(r[3]),
                int(r[2]),
                r[4],
                r[5],
                _finest(r[7]),
                staleness(r[5], built, _finest(r[7]))[0] if built is not None else None,
            ]
        )
    cols = [
        column("entity_id", Type.string, Role.identifier, "Birlik"),
        column("entity_label", Type.string, Role.dimension, "Nomi"),
        column("entity_type", Type.string, Role.annotation, "Turi"),
        column("owner_id", Type.string, Role.identifier, "Tasdiqlangan egasi"),
        column("region_id", Type.string, Role.dimension, "Hudud"),
        column("district", Type.string, Role.dimension, "Tuman"),
        column("price_types", Type.string, Role.annotation, "Narx turlari"),
        column("posted", Type.boolean, Role.annotation, "Sotuvchi e’lon qilgan narx bor"),
        column("products", Type.integer, Role.measure, "Mahsulotlar", "ta"),
        column("observations", Type.integer, Role.measure, "Kuzatuvlar", "ta"),
        column("first_date", Type.date, Role.dimension, "Birinchi kuzatuv"),
        column("last_date", Type.date, Role.dimension, "Oxirgi kuzatuv"),
        column("freq", Type.string, Role.annotation, "Eng mayda chastota"),
        column("stale", Type.boolean, Role.annotation, "Eskirgan (2 × davriylik + 7 kun)"),
    ]
    limitations: list[str] = []
    if aggregates:
        limitations.append(
            f"{aggregates} ta agregat qator (tuman, shahar yoki viloyat o‘rtachasi) ro‘yxatda yo‘q: o‘rtachadan do‘konning "
            "narx siyosati tuzilmaydi."
        )
    if out_rows and not any(r[7] for r in out_rows):
        limitations.append(
            "Bu doirada sotuvchi e’lon qilgan narx yo‘q: qarorlar tarixi e’lon qilingan chegara, kotirovka yoki bitim "
            "narxi bo‘yicha va shunday belgilanadi."
        )
    observations = sum(int(r[9]) for r in out_rows)
    first = min((r[10] for r in out_rows), default=None)
    last = max((r[11] for r in out_rows), default=None)
    stale: bool | None = None
    stale_reason: str | None = None
    if last is not None and built is None:
        limitations.append(NOT_ASSESSED_UZ)
    elif last is not None and built is not None:
        freq = min((r[12] for r in out_rows if r[11] == last), key=FREQ_RANK.__getitem__)
        stale, stale_reason = staleness(last, built, freq)
    params_out = {"dataset_id": dataset_id, "product_key": product_key}
    return AnalyticResult(
        kind=KIND,
        title_uz="Narx qatori bor birliklar",
        context=context,
        params=params_out,
        eligibility=Eligibility(
            eligible=bool(out_rows),
            reasons=[] if out_rows else ["Tanlangan doirada o‘z narx qatori bor birlik yo‘q."],
            requirements={},
        ),
        tables=[table("units", "Birliklar", cols, out_rows)],
        facts=[
            fact("units", "Birliklar", len(out_rows), "ta"),
            fact("aggregates_left_out", "Ro‘yxatga kirmagan agregat qatorlar", aggregates, "ta"),
            fact("last_date", "Oxirgi kuzatuv", last),
            fact("stale", "Eskirgan", stale, note=stale_reason),
        ],
        quality=QualityReport(
            eligible_observations=observations, coverage={"units": len(out_rows)}, limitations=limitations
        ),
        method=DNA.info({"list": "units"}),
        source_refs=[
            source_ref(
                context,
                filters=params_out,
                observation_ids=[],
                observation_count=observations,
                period_start=first,
                period_end=last,
                method_id=DNA.method_id,
                method_version=DNA.version,
                table_name="obs.price_observations",
            )
        ],
        computed_at=now_utc(),
    )
