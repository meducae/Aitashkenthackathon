"""Definitions, thresholds and versions of the synchronized-pricing methods (read by `detection_methods`).

Thresholds are initial engineering hypotheses (TEXNIK-TOPSHIRIQ §3), versioned, and never tuned on a sealed test set.
Priorities and classifications are screening leads for analysts, never findings of coordination."""

from __future__ import annotations

from xray.contracts.results import MethodInfo
from xray.modules.screening.signals.exchange_sync import EXPECTED_WINDOW_WEEKS, METHOD_ID, METHOD_VERSION
from xray.modules.screening.signals.grouping import Thresholds

_T = Thresholds()

EXCHANGE_WEEKLY_SYNC = MethodInfo(
    method_id=METHOD_ID,
    version=METHOD_VERSION,
    description_uz=(
        "Birja reyestri, haftalik: sotuvchining ketma-ket ikki haftadagi narx o‘zgarishi r = 100 × (yangi / eski − 1). "
        "Har mahsulot, hafta va yo‘nalish uchun |r| ≥ min_move_pct bo‘lgan, eng katta va eng kichik r farqi "
        "≤ max_spread_pp bo‘lgan eng ko‘p sotuvchili oyna guruh sifatida olinadi (tenglikda median |r| kattasi, so‘ng "
        "INN lar leksikografik tartibi). Nazorat — o‘sha haftada yaroqli o‘zgarishi bor qolgan sotuvchilar; nomzodlar "
        "nazoratga kirmaydi. d = guruh medianasi − nazorat medianasi (foiz punkti). Qamrov — yaroqli juftli "
        "sotuvchilar / oldingi 8 haftada faol sotuvchilar. Natija: guruhga xos siljish, nazoratda ham o‘xshash siljish, "
        "taqqoslash yetishmaydi yoki nazoratdan yetarli farq yo‘q. Haftalik ma’lumot bir haftadagi bir xil "
        "yo‘nalishdagi siljishni ko‘rsatadi, bir vaqtda qilingan harakatni emas. Natija — tahlilchi uchun yo‘nalish, "
        "kelishuv isboti emas."
    ),
    parameters={
        "min_move_pct": _T.min_move,
        "max_spread_pp": _T.max_spread,
        "min_group": _T.min_group,
        "min_control": _T.min_control,
        "min_gap_pp": _T.min_gap,
        "min_coverage": _T.min_coverage,
        "expected_window_weeks": EXPECTED_WINDOW_WEEKS,
        "measure_default": "start_price",
        "returns": "ana.seller_week_returns, faqat ketma-ket haftalar (gap_weeks = 1)",
        "unit_of_analysis": "yuridik shaxs (INN); faqat tasdiqlangan egalik aloqasi bo‘yicha birlashtiriladi",
    },
    requirements={
        "consecutive_weeks": "Sotuvchining ketma-ket ikki haftada yaroqli bitimi bo‘lishi kerak; uzilish orqali "
        "o‘zgarish hisoblanmaydi.",
        "group": f"Kamida {_T.min_group} ta mustaqil birlik bir yo‘nalishda |r| ≥ {_T.min_move:g}% siljigan bo‘lishi "
        "kerak.",
        "control": f"Nomzodlarsiz kamida {_T.min_control} ta nazorat sotuvchisi kerak; bo‘lmasa «Taqqoslash "
        "yetishmaydi».",
        "coverage": f"Mahsulot va nazorat to‘plamida qamrov kamida {_T.min_coverage:.0%} bo‘lishi kerak.",
        "independence": "Mustaqillik faqat ref.ownership_links dagi tasdiqlangan aloqalar bilan tekshiriladi; aloqa "
        "bo‘lmasa mustaqillik «tasdiqlanmagan» deb ko‘rsatiladi.",
    },
)

METHODS: list[MethodInfo] = [EXCHANGE_WEEKLY_SYNC]
METHODS_BY_ID = {m.method_id: m for m in METHODS}
