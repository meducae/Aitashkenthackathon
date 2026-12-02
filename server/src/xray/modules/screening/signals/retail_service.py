"""Service retail_synchronization (AI-11): the daily retail prices of one price type of one dataset of the current snapshot through the
retail detector (retail_sync.detect, method retail_daily_sync@1) into an investigation queue whose cards can be
recomputed by hand from the listed source lines.

Input: obs.price_observations rows of the dataset with freq day and ONE price type per run, never mixed:
  retail_shelf   a store branch's shelf price (uploaded through the sources price CSV adapter)
  receipt_line   a line of a fiscal receipt entered by an analyst (README decision 11): observed_public, an
                 analyst-submitted sample, not a census; the sample limitations are carried in the notes and
                 limitations of every result. Rows the snapshot marks not eligible and rows without a region
are excluded and counted. History before date_from (RetailParams windows) is read so the expected owners and the
single-jump history exist on date_from; results start on date_from and use no observation after date_to.

Module-local request and ServiceSpec until the lead promotes them to contracts/analytics.py."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

import pandas as pd
from pydantic import Field, model_validator

from xray.contracts.analytics import AnalyticsContext, StrictModel
from xray.contracts.results import (
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    ResultTable,
    SourceRef,
)
from xray.core.schemas import Eligibility
from xray.core.timeutil import utcnow
from xray.modules.screening.signals import retail_sync
from xray.modules.screening.signals.common import DatasetInfo, col, data_context, require_dataset, table
from xray.modules.screening.signals.grouping import Thresholds

SERVICE_NAME = "retail_synchronization"
PATH = "/analysis/retail-synchronization"
PERMISSION = "signals.read"
KIND = "screening.retail_synchronization"
PRICE_TYPES = ("retail_shelf", "receipt_line")  # one per run, never mixed
TITLES = {
    "retail_shelf": "Chakana narxlar sinxronligi (kunlik javon narxlari)",
    "receipt_line": "Chakana narxlar sinxronligi (kunlik chek qatorlari)",
}
TITLE = TITLES["retail_shelf"]
PRICE_TYPE_UZ = {
    "retail_shelf": "javon narxlari (retail_shelf)",
    "receipt_line": "chek qatorlari (receipt_line)",
}
# receipts (README decision 11): entered by analysts from official receipt pages, observed_public, a sample
RECEIPT_NOTES = [
    "Chek qatorlari — tahlilchilar kiritgan namuna, to‘liq ro‘yxat (census) emas: chek kiritilmagan kun narx "
    "o‘zgarmagan degani emas va bo‘sh kun juftlikni uzadi; qamrov kiritilgan cheklar bilan cheklangan.",
    "Chek narxi — sotuv narxi (chegirma bilan bo‘lishi mumkin); javon narxlari bilan bitta hisobda "
    "aralashtirilmaydi.",
    "Bir filial, SKU va kun uchun turli narxli chek qatorlari zid deb ajratiladi.",
    "Aksiya holati ko‘rsatilmagan qatorlar juftligi guruh hisobida qatnashmaydi: navbat bo‘sh bo‘lishi mumkin.",
]
HISTORY_DAYS = (
    max(retail_sync.RetailParams().expected_window_days, retail_sync.RetailParams().jump_window_days) + 1
)

LIMITATIONS = [
    "Natija — tahlilchi uchun tekshiruv navbati. U til biriktirish yoki kelishuv isboti emas; tartib — ehtimol "
    "emas.",
    "Egasi noma’lum yozuvlar dalil sifatida ko‘rinadi, lekin guruh ovozi olinmaydi; filiallar egasi bo‘yicha bitta "
    "qiymatga (median) birlashtiriladi.",
    "Aksiya bilan bog‘liq yoki aksiya holati noma’lum juftliklar guruh hisobida qatnashmaydi.",
    "Chegaralar versiyalangan muhandislik farazlari; yopiq test to‘plamida sozlanmagan.",
]

_T = Thresholds()
RETAIL_DAILY_SYNC = MethodInfo(
    method_id=retail_sync.METHOD_ID,
    version=retail_sync.METHOD_VERSION,
    description_uz=(
        "Kunlik javon narxlari: har filial uchun ketma-ket kalendar kunlaridagi o‘zgarish r = 100 (yangi / eski − 1); "
        "aksiya juftliklari chiqariladi; egasi, hududi va kuni bo‘yicha filiallar medianasi. Har SKU va kun uchun "
        f"kamida {_T.min_group} egasi bir yo‘nalishda |r| ≥ {_T.min_move:g}% va tarqoqlik ≤ {_T.max_spread:g} pp — "
        "guruh. Oldindan belgilangan nazorat to‘plami (nazorat hududlari yoki qidiruv to‘plamining qolgan egalari) "
        "bilan farq d = guruh medianasi − nazorat medianasi. Ketma-ket signal kunlari — epizod; takror uchun "
        "oraliqda kuzatilgan signalsiz kun kerak. Alohida keskin o‘zgarishlar: 28 kunlik tarix medianasidan "
        "max(5 pp, 3 × 1,4826 × MAD) dan katta og‘ish."
    ),
    parameters={
        "min_move_pct": _T.min_move,
        "max_spread_pp": _T.max_spread,
        "min_group": _T.min_group,
        "min_control": _T.min_control,
        "min_gap_pp": _T.min_gap,
        "min_coverage": _T.min_coverage,
        "expected_window_days": retail_sync.RetailParams().expected_window_days,
        "repeat_window_days": retail_sync.RetailParams().repeat_window_days,
        "jump_window_days": retail_sync.RetailParams().jump_window_days,
        "jump_min_history": retail_sync.RetailParams().jump_min_history,
        "jump_min_pp": retail_sync.RetailParams().jump_min_pp,
        "jump_mad_k": retail_sync.RetailParams().jump_mad_k,
    },
    requirements={
        "daily": "Kunlik chakana narxlar, bitta narx turi (retail_shelf yoki receipt_line, freq day; turlar "
        "aralashtirilmaydi); oylik yoki haftalik qatorlardan kunlik xulq chiqarilmaydi.",
        "consecutive_days": "Faqat ketma-ket kalendar kunlari juftligi; bo‘sh kun juftlikni uzadi.",
        "owners": f"Kamida {_T.min_group} ta ma’lum egasi bo‘lgan sotuvchi; egasi noma’lumlar ovoz bermaydi.",
        "control": f"Nazorat to‘plamida kamida {_T.min_control} egasi va ikkala to‘plamda kamida "
        f"{int(100 * _T.min_coverage)}% qamrov.",
    },
)


class RetailSyncRequest(StrictModel):
    dataset_id: str = Field(min_length=1, max_length=120)
    price_type: Literal["retail_shelf", "receipt_line"] = "retail_shelf"  # one per run
    product_key: list[str] = Field(default_factory=list, max_length=50)
    search_region: list[str] = Field(default_factory=list, max_length=14)  # empty: every region on its own
    control_region: list[str] = Field(
        default_factory=list, max_length=14
    )  # empty: the rest of the search set
    owner_id: list[str] = Field(
        default_factory=list, max_length=50
    )  # list only cards and jumps with these owners
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=50, ge=1, le=200)  # queue rows
    evidence: int = Field(default=5, ge=0, le=20)  # cards (from the top of the queue) with their branch pairs

    @model_validator(mode="after")
    def _check(self) -> RetailSyncRequest:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        if set(self.search_region) & set(self.control_region):
            raise ValueError("a region cannot be in both the search and the control set")
        if self.control_region and not self.search_region:
            raise ValueError("control_region needs search_region")
        return self


QUEUE_COLUMNS = [
    col("rank", ColumnType.integer, ColumnRole.identifier, "Navbatdagi o‘rin"),
    col("product_key", ColumnType.string, ColumnRole.identifier, "SKU (qadoq bilan)"),
    col("search_set", ColumnType.string, ColumnRole.dimension, "Qidiruv to‘plami (hududlar)"),
    col("direction", ColumnType.string, ColumnRole.dimension, "Yo‘nalish"),
    col("start", ColumnType.date, ColumnRole.dimension, "Boshlanish"),
    col("end", ColumnType.date, ColumnRole.dimension, "Tugash"),
    col("selected_date", ColumnType.date, ColumnRole.dimension, "Tanlangan kun (eng katta |d|)"),
    col("days", ColumnType.integer, ColumnRole.measure, "Signal kunlari", "kun"),
    col("repeated", ColumnType.boolean, ColumnRole.annotation, "Takroriy (oraliqda signalsiz kun bilan)"),
    col("owners", ColumnType.string, ColumnRole.identifier, "Guruh egalari"),
    col("n_owners", ColumnType.integer, ColumnRole.measure, "Egalar soni", "ta"),
    col("group_median", ColumnType.number, ColumnRole.measure, "Guruh medianasi r", "%"),
    col("control_median", ColumnType.number, ColumnRole.measure, "Nazorat medianasi r", "%"),
    col("d_pp", ColumnType.number, ColumnRole.measure, "Farq d", "pp"),
    col("coverage", ColumnType.number, ColumnRole.measure, "Qidiruv qamrovi", "ulush"),
    col("control_coverage", ColumnType.number, ColumnRole.measure, "Nazorat qamrovi", "ulush"),
    col(
        "attached_jumps",
        ColumnType.integer,
        ColumnRole.measure,
        "Kartaga biriktirilgan keskin o‘zgarishlar",
        "ta",
    ),
]
EVIDENCE_COLUMNS = [
    col("rank", ColumnType.integer, ColumnRole.identifier, "Navbatdagi o‘rin"),
    col("role", ColumnType.string, ColumnRole.dimension, "Rol (guruh / nazorat)"),
    col("owner_id", ColumnType.string, ColumnRole.identifier, "Egasi"),
    col("entity_id", ColumnType.string, ColumnRole.identifier, "Filial"),
    col("region_id", ColumnType.string, ColumnRole.dimension, "Hudud"),
    col("prev_date", ColumnType.date, ColumnRole.dimension, "Oldingi kun"),
    col("obs_date", ColumnType.date, ColumnRole.dimension, "Kun"),
    col("price_before", ColumnType.number, ColumnRole.measure, "Narx (oldin)", "so‘m"),
    col("price_after", ColumnType.number, ColumnRole.measure, "Narx (keyin)", "so‘m"),
    col("r", ColumnType.number, ColumnRole.measure, "O‘zgarish r", "%"),
    col("row_id", ColumnType.string, ColumnRole.identifier, "Kuzatuv"),
    col("prev_row_id", ColumnType.string, ColumnRole.identifier, "Oldingi kuzatuv"),
    col("source_file_id", ColumnType.string, ColumnRole.identifier, "Manba fayl"),
    col("source_line", ColumnType.integer, ColumnRole.identifier, "Manba satri"),
]
JUMP_COLUMNS = [
    col("owner_id", ColumnType.string, ColumnRole.identifier, "Egasi"),
    col("product_key", ColumnType.string, ColumnRole.identifier, "SKU (qadoq bilan)"),
    col("obs_date", ColumnType.date, ColumnRole.dimension, "Kun"),
    col("direction", ColumnType.string, ColumnRole.dimension, "Yo‘nalish"),
    col("r", ColumnType.number, ColumnRole.measure, "O‘zgarish r", "%"),
    col("median", ColumnType.number, ColumnRole.measure, "28 kunlik median", "%"),
    col("mad", ColumnType.number, ColumnRole.measure, "MAD", "pp"),
    col("limit", ColumnType.number, ColumnRole.measure, "Chegara", "pp"),
]
NOT_ASSESSED_COLUMNS = [
    col("owner_id", ColumnType.string, ColumnRole.identifier, "Egasi"),
    col("product_key", ColumnType.string, ColumnRole.identifier, "SKU (qadoq bilan)"),
    col("obs_date", ColumnType.date, ColumnRole.dimension, "Kun"),
    col("r", ColumnType.number, ColumnRole.measure, "O‘zgarish r", "%"),
    col("history", ColumnType.integer, ColumnRole.measure, "Yaroqli tarix", "kun"),
    col("reason_uz", ColumnType.string, ColumnRole.annotation, "Sabab"),
]
QUALITY_COLUMNS = [
    col("row_id", ColumnType.string, ColumnRole.identifier, "Kuzatuv"),
    col("reason", ColumnType.string, ColumnRole.annotation, "Sabab kodi"),
    col("reason_uz", ColumnType.string, ColumnRole.annotation, "Sabab"),
    col("entity_id", ColumnType.string, ColumnRole.identifier, "Filial"),
    col("product_key", ColumnType.string, ColumnRole.identifier, "SKU (qadoq bilan)"),
    col("obs_date", ColumnType.date, ColumnRole.dimension, "Kun"),
    col("source_file_id", ColumnType.string, ColumnRole.identifier, "Manba fayl"),
    col("source_line", ColumnType.integer, ColumnRole.identifier, "Manba satri"),
]


def _empty_tables() -> list[ResultTable]:
    return [
        table("queue", "Tekshiruv navbati", QUEUE_COLUMNS, []),
        table("evidence", "Kartalar dalili: filial juftliklari", EVIDENCE_COLUMNS, []),
        table("single_jumps", "Alohida keskin o‘zgarishlar", JUMP_COLUMNS, []),
        table("jumps_not_assessed", "Tarixi yetarli bo‘lmagan o‘zgarishlar", NOT_ASSESSED_COLUMNS, []),
        table("quality", "Sifat: ajratilgan yozuvlar va juftliklar", QUALITY_COLUMNS, []),
    ]


def _source(
    info: DatasetInfo, ctx: AnalyticsContext, req: RetailSyncRequest, n: int, frame: pd.DataFrame
) -> SourceRef:
    days = frame["obs_date"] if not frame.empty else pd.Series([], dtype=object)
    return SourceRef(
        dataset_id=info.dataset_id,
        provenance=info.provenance,
        snapshot_id=ctx.snapshot_id,
        table="obs.price_observations",
        observation_count=n,
        period_start=req.date_from or (min(days) if len(days) else None),
        period_end=req.date_to or (max(days) if len(days) else None),
        filters={
            "price_type": req.price_type,
            "freq": "day",
            "product_key": req.product_key,
            "search_region": req.search_region,
            "control_region": req.control_region,
        },
        method_id=retail_sync.METHOD_ID,
        method_version=retail_sync.METHOD_VERSION,
    )


def load_retail_prices(con: Any, req: RetailSyncRequest) -> tuple[pd.DataFrame, dict[str, int]]:
    """The detector's input frame of the request's one price type, and the counts of rows excluded before it (not
    eligible, no region)."""
    where = ["dataset_id = ?", "price_type = ?", "freq = 'day'"]
    args: list[Any] = [req.dataset_id, req.price_type]
    if req.product_key:
        where.append(f"product_key IN ({', '.join('?' * len(req.product_key))})")
        args += req.product_key
    if req.date_from is not None:
        where.append("obs_date >= ?")
        args.append(req.date_from - timedelta(days=HISTORY_DAYS))
    if req.date_to is not None:
        where.append("obs_date <= ?")
        args.append(req.date_to)
    frame = con.execute(
        "SELECT CAST(obs_date AS DATE) AS obs_date, region_id, entity_id, owner_id, product_key, "
        "product_id AS sku, price_value AS price, coalesce(promo, 'unknown') AS promo, data_class, "
        "observation_id AS row_id, _file_id AS source_file_id, _line AS source_line, eligible "
        f"FROM obs.price_observations WHERE {' AND '.join(where)} ORDER BY obs_date, entity_id, product_key",
        args,
    ).df()
    if frame.empty:
        return frame.drop(columns=["eligible"]), {}
    frame["obs_date"] = pd.to_datetime(
        frame["obs_date"]
    ).dt.date  # python dates, as the detector compares them
    eligible = frame["eligible"].eq(True)
    has_region = frame["region_id"].notna()
    # counted inside the requested period only (the history rows before date_from are input, not the result)
    in_period = (
        frame["obs_date"] >= req.date_from if req.date_from is not None else pd.Series(True, frame.index)
    )
    excluded = {
        "not_eligible": int((~eligible & in_period).sum()),
        "no_region": int((eligible & ~has_region & in_period).sum()),
    }
    frame = frame[eligible & has_region].drop(columns=["eligible"])
    return frame.reset_index(drop=True), {k: v for k, v in excluded.items() if v}


def retail_synchronization(ctx: AnalyticsContext, req: RetailSyncRequest) -> AnalyticResult:
    con = ctx.duck()
    info = require_dataset(con, req.dataset_id)
    params = req.model_dump(mode="json")
    frame, excluded = load_retail_prices(con, req)
    title = TITLES[req.price_type]
    type_notes = [
        f"Narx turi: {PRICE_TYPE_UZ[req.price_type]}.",
        *(RECEIPT_NOTES if req.price_type == "receipt_line" else []),
    ]
    limitations = [*LIMITATIONS, *(RECEIPT_NOTES if req.price_type == "receipt_line" else [])]

    def ineligible(reasons: list[str]) -> AnalyticResult:
        return AnalyticResult(
            kind=KIND,
            title_uz=title,
            context=data_context(info, ctx.snapshot_id, type_notes),
            params=params,
            eligibility=Eligibility(
                eligible=False, reasons=reasons, requirements=RETAIL_DAILY_SYNC.requirements
            ),
            tables=_empty_tables(),
            quality=QualityReport(
                excluded_observations=sum(excluded.values()),
                exclusion_reasons=excluded,
                limitations=limitations,
            ),
            method=RETAIL_DAILY_SYNC,
            source_refs=[_source(info, ctx, req, 0, frame)],
            computed_at=utcnow(),
        )

    if frame.empty:
        return ineligible(
            [f"Ma’lumotlar to‘plamida tanlangan oraliqda kunlik {PRICE_TYPE_UZ[req.price_type]} yo‘q."]
        )
    regions = set(frame["region_id"].astype(str))
    missing = sorted((set(req.search_region) | set(req.control_region)) - regions)
    if req.search_region and not set(req.search_region) & regions:
        return ineligible([f"Qidiruv hududlarida kuzatuv yo‘q: {', '.join(req.search_region)}"])
    result = retail_sync.detect(
        frame,
        search_regions=req.search_region,
        control_regions=req.control_region,
        product_keys=req.product_key,
        date_from=req.date_from,
        date_to=req.date_to,
    )
    wanted = set(req.owner_id)
    episodes = [e for e in result.episodes if not wanted or wanted & set(e.members)]
    queue = []
    for rank, ep in enumerate(episodes[: req.limit], start=1):
        a = ep.selected.assessment
        queue.append(
            [
                rank,
                ep.product_key,
                ep.region,
                ep.direction,
                ep.start,
                ep.end,
                ep.selected.day,
                len(ep.days),
                ep.repeated,
                ",".join(ep.members),
                len(ep.members),
                a.group_median,
                a.control_median,
                a.d_pp,
                ep.selected.coverage,
                ep.selected.control_coverage,
                len(ep.jumps),
            ]
        )
    evidence = []
    for rank, ep in enumerate(episodes[: min(req.evidence, req.limit)], start=1):
        card = retail_sync.export_card(result, ep)
        for p in card["pairs"]:
            evidence.append(
                [
                    rank,
                    p["role"],
                    p["owner_id"],
                    p["entity_id"],
                    p["region_id"],
                    p["prev_date"],
                    p["obs_date"],
                    p["price_before"],
                    p["price_after"],
                    p["r"],
                    p["row_id"],
                    p["prev_row_id"],
                    p["source_file_id"],
                    p["source_line"],
                ]
            )
    jumps = [j for j in result.jumps if not wanted or j["owner_id"] in wanted]
    jump_rows = [
        [
            j["owner_id"],
            j["product_key"],
            j["obs_date"],
            j["direction"],
            j["r"],
            j["median"],
            j["mad"],
            j["limit"],
        ]
        for j in jumps
    ]
    not_assessed = [
        [j["owner_id"], j["product_key"], j["obs_date"], j["r"], j["history"], j["reason_uz"]]
        for j in result.jump_reasons
        if not wanted or j["owner_id"] in wanted
    ]
    quality_rows = [
        [
            q.get("row_id"),
            q["reason"],
            q.get("reason_uz", retail_sync.QUALITY_REASONS_UZ.get(q["reason"])),
            q.get("entity_id"),
            q.get("product_key"),
            q.get("obs_date"),
            q.get("source_file_id"),
            q.get("source_line"),
        ]
        for q in result.quality
    ]
    reasons = [f"Hududlarda kuzatuv yo‘q: {', '.join(missing)}"] if missing else []
    if not result.episodes:
        reasons.append("Tanlangan oraliqda guruhga xos sinxron o‘zgarish topilmadi.")
    by_reason: dict[str, int] = dict(excluded)
    for q in result.quality:
        by_reason[q["reason"]] = by_reason.get(q["reason"], 0) + 1
    known_share = float(frame["owner_id"].notna().mean())
    notes = [
        *type_notes,
        *([] if known_share == 1.0 else [f"Egasi ma’lum yozuvlar ulushi: {known_share:.0%}."]),
    ]
    return AnalyticResult(
        kind=KIND,
        title_uz=title,
        context=data_context(info, ctx.snapshot_id, notes),
        params=params,
        eligibility=Eligibility(eligible=True, reasons=reasons, requirements=RETAIL_DAILY_SYNC.requirements),
        tables=[
            table("queue", "Tekshiruv navbati", QUEUE_COLUMNS, queue),
            table("evidence", "Kartalar dalili: filial juftliklari", EVIDENCE_COLUMNS, evidence),
            table("single_jumps", "Alohida keskin o‘zgarishlar", JUMP_COLUMNS, jump_rows),
            table(
                "jumps_not_assessed",
                "Tarixi yetarli bo‘lmagan o‘zgarishlar",
                NOT_ASSESSED_COLUMNS,
                not_assessed,
            ),
            table("quality", "Sifat: ajratilgan yozuvlar va juftliklar", QUALITY_COLUMNS, quality_rows),
        ],
        facts=[
            Fact(name="cards", label_uz="Navbatdagi kartalar", value=len(episodes), unit="ta"),
            Fact(
                name="repeated_cards",
                label_uz="Takroriy kartalar",
                value=sum(1 for e in episodes if e.repeated),
                unit="ta",
            ),
            Fact(name="single_jumps", label_uz="Alohida keskin o‘zgarishlar", value=len(jumps), unit="ta"),
            Fact(
                name="owners_screened",
                label_uz="Tekshirilgan egalar",
                value=int(frame["owner_id"].dropna().nunique()),
                unit="ta",
            ),
            Fact(name="data_class", label_uz="Ma’lumot sinfi", value=result.data_class),
        ],
        quality=QualityReport(
            eligible_observations=len(frame),
            excluded_observations=sum(excluded.values()),
            exclusion_reasons=by_reason,
            limitations=limitations,
        ),
        method=RETAIL_DAILY_SYNC,
        source_refs=[_source(info, ctx, req, len(frame), frame)],
        computed_at=utcnow(),
    )
