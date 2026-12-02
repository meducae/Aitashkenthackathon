"""analysis_limitations and detection_methods.

analysis_limitations: for a topic, every prerequisite with its state (met, partial, missing), the evidence counted in
the current snapshot and the exact missing source. Nothing is asserted that the snapshot does not show.
detection_methods: the definitions, thresholds, prerequisites and versions of every statistical and signal method."""

from __future__ import annotations

import json
from typing import Any

from xray.contracts.analytics import AnalyticsContext, LimitationsRequest, MethodsRequest
from xray.contracts.results import AnalyticResult, MethodInfo, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.schemas import OBSERVED_FAMILY, DataContext, Eligibility, Provenance
from xray.modules.screening.stats.common import column, data_context, duck, fact, now_utc, table
from xray.modules.screening.stats.methods import LIMITATIONS, METHODS

KIND = "screening.limitations"
TITLE = "Tahlil cheklovlari"
FORECAST_MIN_MONTHS = 24
STATE_LABEL_UZ = {"met": "Bajarilgan", "partial": "Qisman", "missing": "Yo‘q"}


def _one(con: Any, sql: str, params: list[Any] | None = None) -> Any:
    row = con.execute(sql, params or []).fetchone()
    return row[0] if row else None


def _observed_classes() -> list[str]:
    return sorted(OBSERVED_FAMILY)


def _rows_general(con: Any, dataset_id: str, context: DataContext) -> list[list[Any]]:
    marks = ", ".join("?" for _ in OBSERVED_FAMILY)
    observed_entities = int(
        _one(
            con,
            "SELECT count(DISTINCT dataset_id || ':' || entity_id) FROM obs.price_observations"
            f" WHERE data_class IN ({marks}) AND market_type IN ('exchange', 'wholesale', 'retail')",
            _observed_classes(),
        )
        or 0
    )
    owners = int(
        _one(
            con,
            "SELECT count(DISTINCT coalesce(owner_id, entity_id)) FROM obs.entities e WHERE real_identity"
            f" AND dataset_id IN (SELECT DISTINCT dataset_id FROM obs.price_observations WHERE data_class IN ({marks}))",
            _observed_classes(),
        )
        or 0
    )
    quarantined = int(
        _one(
            con,
            "SELECT count(*) FROM norm.deals WHERE dataset_id = ? AND reliability_state = 'quarantined'",
            [dataset_id],
        )
        or 0
    )
    rows: list[list[Any]] = [
        [
            "data_class",
            "Ma’lumot sinfi",
            "met" if context.provenance.value in OBSERVED_FAMILY else "partial",
            f"«{context.dataset_label}»: {context.provenance.value}.",
            "Sintetik ma’lumotda natija usulni ko‘rsatadi, real bozor haqida xulosa emas."
            if context.provenance == Provenance.synthetic_evaluation
            else "Kuzatilgan ma’lumot: manbasi ko‘rsatiladi.",
        ],
        [
            "observed_sellers",
            "Kuzatilgan sotuvchi darajasidagi narxlar",
            "met" if owners >= 3 else ("partial" if observed_entities else "missing"),
            f"Kuzatilgan sinfdagi narx qatorlari bor korxonalar: {observed_entities}; nomi ochiq e’lon qilingan mustaqil "
            f"egalar: {owners}.",
            "Guruh skriningi kamida 3 ta mustaqil egani talab qiladi.",
        ],
        [
            "quality",
            "Karantindagi yozuvlar",
            "met" if quarantined == 0 else "partial",
            f"Karantinda: {quarantined} ta bitim (sukut bo‘yicha tahlilga kirmaydi).",
            "Ta’sirini data_contamination xizmati ko‘rsatadi.",
        ],
    ]
    return rows


def _rows_fiscal(con: Any) -> list[list[Any]]:
    lines = int(_one(con, "SELECT count(*) FROM fiscal.line_items") or 0)
    return [
        [
            "fiscal_receipts",
            "Fiskal cheklar (Soliq, FAIR PRICE eksporti)",
            "met" if lines else "missing",
            f"fiscal.line_items: {lines} ta qator.",
            "Ruxsat etilgan eksport kutilmoqda (awaiting_authorization): chek yaxlitligi tahlili ishlamaydi."
            if not lines
            else "Ruxsat etilgan fiskal yozuvlar mavjud.",
        ]
    ]


def _rows_retail(con: Any) -> list[list[Any]]:
    retail = int(_one(con, "SELECT count(*) FROM retail.observations") or 0)
    marks = ", ".join("?" for _ in OBSERVED_FAMILY)
    store_level = int(
        _one(
            con,
            "SELECT count(*) FROM obs.price_observations p JOIN obs.entities e USING (dataset_id, entity_id)"
            f" WHERE p.market_type = 'retail' AND p.data_class IN ({marks}) AND e.entity_type IN ('store', 'branch',"
            " 'enterprise')",
            _observed_classes(),
        )
        or 0
    )
    aggregates = int(
        _one(
            con,
            "SELECT count(*) FROM obs.price_observations WHERE price_type IN ('average_market', 'district_average')",
        )
        or 0
    )
    return [
        [
            "store_prices",
            "Do‘kon darajasidagi chakana narxlar",
            "met" if store_level else "missing",
            f"Kuzatilgan do‘kon/korxona chakana narxlari: {store_level}; retail.observations: {retail}.",
            "Chakana sotuvchi profili va do‘kon darajasidagi skrining faqat ruxsat etilgan eksport bilan.",
        ],
        [
            "aggregate_prices",
            "Agregat chakana narxlar (SIAT, narxtahlil)",
            "met" if aggregates else "missing",
            f"O‘rtacha va tuman o‘rtacha narx kuzatuvlari: {aggregates}.",
            "Agregat qatorlardan alohida do‘kon xulqi haqida xulosa chiqarilmaydi.",
        ],
    ]


def _rows_ownership(con: Any, dataset_id: str) -> list[list[Any]]:
    total = int(_one(con, "SELECT count(*) FROM obs.entities WHERE dataset_id = ?", [dataset_id]) or 0)
    verified = int(
        _one(con, "SELECT count(*) FROM obs.entities WHERE dataset_id = ? AND owner_verified", [dataset_id])
        or 0
    )
    state = "met" if total and verified == total else ("partial" if verified else "missing")
    return [
        [
            "verified_ownership",
            "Tasdiqlangan egalik (mustaqil egalar)",
            state,
            f"Birliklar: {total}; egasi tasdiqlangan: {verified}.",
            "Tasdiqlanmagan birliklar mustaqil deb faraz qilinadi; bir egaga tegishli filiallar alohida raqobatchi "
            "sifatida sanalishi mumkin.",
        ]
    ]


def _rows_regional(con: Any) -> list[list[Any]]:
    districts = int(
        _one(con, "SELECT count(DISTINCT district) FROM obs.price_observations WHERE district IS NOT NULL")
        or 0
    )
    ref_districts = int(
        _one(con, "SELECT count(DISTINCT district) FROM ref.series WHERE district IS NOT NULL") or 0
    )
    return [
        [
            "district_prices",
            "Tuman darajasidagi narxlar",
            "met" if districts else "missing",
            f"obs qatlamida tumanlar: {districts}; ref.series tumanlari: {ref_districts}.",
            "Tuman taqqoslash faqat kuzatilgan tumanlar bo‘yicha.",
        ],
        [
            "store_coordinates",
            "Do‘kon koordinatalari",
            "missing",
            "Snapshot shartnomasida koordinata ustuni yo‘q.",
            "Masofa yoki yo‘l vaqti bo‘yicha xizmat hududlari (catchment) qurilmaydi: bu ma’lumot sharti.",
        ],
        [
            "market_shares",
            "Bozor ulushlari",
            "missing",
            "Savdo hajmi yoki tasdiqlangan ulushlar yo‘q.",
            "Do‘konlar sonidan bozor ulushi baholanmaydi.",
        ],
    ]


def _rows_forecast(con: Any, dataset_id: str, product_key: str | None) -> list[list[Any]]:
    if not product_key:
        return [
            [
                "product",
                "Mahsulot tanlanmagan",
                "missing",
                "product_key berilmagan.",
                f"Prognoz uchun mahsulotning kamida {FORECAST_MIN_MONTHS} oylik tarixi kerak.",
            ]
        ]
    months = int(
        _one(
            con,
            "SELECT count(DISTINCT month) FROM norm.deals WHERE dataset_id = ? AND product_key = ? AND eligible",
            [dataset_id, product_key],
        )
        or 0
    )
    obs_months = int(
        _one(
            con,
            "SELECT count(DISTINCT date_trunc('month', obs_date)) FROM obs.price_observations WHERE dataset_id = ?"
            " AND product_key = ? AND eligible",
            [dataset_id, product_key],
        )
        or 0
    )
    best = max(months, obs_months)
    return [
        [
            "history",
            "Prognoz uchun tarix",
            "met" if best >= FORECAST_MIN_MONTHS else ("partial" if best else "missing"),
            f"Kuzatilgan oylar: {best} (kerak: {FORECAST_MIN_MONTHS}).",
            "Tarix qisqa bo‘lsa prognoz berilmaydi.",
        ]
    ]


def _rows_concentration(con: Any, dataset_id: str) -> list[list[Any]]:
    quarters = int(
        _one(con, "SELECT count(*) FROM ana.concentration_quarter WHERE dataset_id = ?", [dataset_id]) or 0
    )
    return [
        [
            "exchange_shares",
            "Birja savdosidagi ulushlar",
            "met" if quarters else "missing",
            f"ana.concentration_quarter: {quarters} ta mahsulot-chorak.",
            "HHI va CR4 faqat birjada sotilgan hajmni tavsiflaydi.",
        ],
        [
            "total_market",
            "Bozorning umumiy hajmi (ishlab chiqarish + import − eksport)",
            "missing",
            "Snapshotda umumiy bozor hajmi manbasi yo‘q.",
            "Birja ulushlari butun bozor ulushi emas; ustunlik haqida xulosa chiqarilmaydi.",
        ],
    ]


def analysis_limitations(ctx: AnalyticsContext, req: LimitationsRequest) -> AnalyticResult:
    context = data_context(ctx, req.dataset_id)
    con = duck(ctx)
    builders = {
        "general": lambda: _rows_general(con, req.dataset_id, context),
        "fiscal_receipts": lambda: _rows_fiscal(con),
        "retail_prices": lambda: _rows_retail(con),
        "ownership": lambda: _rows_ownership(con, req.dataset_id),
        "regional_retail": lambda: _rows_regional(con),
        "forecast": lambda: _rows_forecast(con, req.dataset_id, req.product_key),
        "concentration": lambda: _rows_concentration(con, req.dataset_id),
    }
    rows = builders[req.topic]()
    cols = [
        column("prerequisite", Type.string, Role.identifier, "Shart"),
        column("label", Type.string, Role.dimension, "Nomi"),
        column(
            "state",
            Type.string,
            Role.annotation,
            "Holat",
            description="; ".join(f"{k} — {v}" for k, v in STATE_LABEL_UZ.items()),
        ),
        column("evidence", Type.string, Role.annotation, "Snapshotdagi dalil"),
        column("consequence", Type.string, Role.annotation, "Oqibati"),
    ]
    missing = [r for r in rows if r[2] == "missing"]
    facts = [
        fact("prerequisites", "Shartlar", len(rows), "ta"),
        fact("missing", "Yo‘q", len(missing), "ta"),
        fact("partial", "Qisman", sum(1 for r in rows if r[2] == "partial"), "ta"),
    ]
    return AnalyticResult(
        kind=KIND,
        title_uz=f"{TITLE}: {req.topic}",
        context=context,
        params=req.model_dump(mode="json"),
        eligibility=Eligibility(eligible=True),
        tables=[table("prerequisites", "Zarur shartlar", cols, rows)],
        facts=facts,
        quality=QualityReport(limitations=[f"{r[1]}: {r[4]}" for r in missing]),
        method=LIMITATIONS.info({"topic": req.topic}),
        computed_at=now_utc(),
    )


def _all_methods() -> list[tuple[str, MethodInfo, str, list[str]]]:
    """(owner, info, name, references) of every method: stats specs, then signals methods when present."""
    out = [(m.owner, m.info(dict(m.thresholds)), m.name_uz, list(m.references)) for m in METHODS]
    try:
        from xray.modules.screening.signals.methods import METHODS as SIGNAL_METHODS
    except ModuleNotFoundError:  # pragma: no cover - signals is a separate sub-package
        SIGNAL_METHODS = []
    out.extend(("signals", m, m.method_id, []) for m in SIGNAL_METHODS)
    return out


def detection_methods(ctx: AnalyticsContext, req: MethodsRequest) -> AnalyticResult:
    methods = _all_methods()
    selected = [m for m in methods if req.method_id in (None, m[1].method_id)]
    rows = [
        [
            info.method_id,
            info.version,
            owner,
            name,
            info.description_uz,
            json.dumps(info.parameters, ensure_ascii=False, default=str),
            json.dumps(info.requirements, ensure_ascii=False),
            " | ".join(references),
        ]
        for owner, info, name, references in selected
    ]
    cols = [
        column("method_id", Type.string, Role.identifier, "Usul"),
        column("version", Type.string, Role.annotation, "Versiya"),
        column("owner", Type.string, Role.annotation, "Modul"),
        column("name", Type.string, Role.dimension, "Nomi"),
        column("description", Type.string, Role.annotation, "Ta’rif"),
        column("thresholds", Type.string, Role.annotation, "Chegaralar (JSON)"),
        column("prerequisites", Type.string, Role.annotation, "Shartlar (JSON)"),
        column("references", Type.string, Role.annotation, "Manbalar"),
    ]
    reasons = []
    if not selected:
        reasons.append(
            f"«{req.method_id}» usuli ro‘yxatda yo‘q. Mavjud: {', '.join(m[1].method_id for m in methods)}."
        )
    context = DataContext(
        dataset_id="method_registry",
        dataset_label="Usullar reyestri (kod)",
        provenance=Provenance.estimated_parameters,
        snapshot_id=ctx.snapshot_id,
        notes=["Usul ta’riflari koddan olinadi; ma’lumot emas."],
    )
    return AnalyticResult(
        kind="screening.methods",
        title_uz="Usullar ta’rifi",
        context=context,
        params=req.model_dump(mode="json"),
        eligibility=Eligibility(eligible=bool(selected), reasons=reasons),
        tables=[table("methods", "Usullar", cols, rows)],
        facts=[fact("methods", "Usullar", len(rows), "ta")],
        method=MethodInfo(method_id="method_registry", version="1.0.0", description_uz="Usullar reyestri."),
        computed_at=now_utc(),
    )
