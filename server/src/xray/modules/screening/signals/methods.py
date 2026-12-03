"""Definitions, thresholds and versions of the synchronized-pricing methods (read by `detection_methods`).

Thresholds are initial engineering hypotheses (TEXNIK-TOPSHIRIQ §3), versioned, and never tuned on a sealed test set.
Priorities and classifications are screening leads for analysts, never findings of coordination."""

from __future__ import annotations

from xray.contracts.results import MethodInfo
from xray.modules.screening.signals.exchange_sync import EXPECTED_WINDOW_WEEKS, METHOD_ID, METHOD_VERSION
from xray.modules.screening.signals.grouping import Thresholds
from xray.modules.screening.signals.parallel import METHOD_ID as PARALLEL_METHOD_ID
from xray.modules.screening.signals.parallel import METHOD_VERSION as PARALLEL_METHOD_VERSION
from xray.modules.screening.signals.residual import MAX_UNITS_PER_PRODUCT as RESIDUAL_MAX_UNITS
from xray.modules.screening.signals.residual import METHOD_ID as RESIDUAL_METHOD_ID
from xray.modules.screening.signals.residual import METHOD_VERSION as RESIDUAL_METHOD_VERSION
from xray.modules.screening.signals.residual import MIN_MARKET_UNITS as RESIDUAL_MIN_MARKET_UNITS
from xray.modules.screening.signals.retail_service import RETAIL_DAILY_SYNC

_T = Thresholds()
WEEKS_UZ = (
    "faqat to‘liq haftalar: hafta boshi (dushanba) + 6 kun ≤ date_to (2-versiya; 1-versiya date_to tushgan haftani "
    "ham qo‘shardi)"
)

EXCHANGE_WEEKLY_SYNC = MethodInfo(
    method_id=METHOD_ID,
    version=METHOD_VERSION,
    description_uz=(
        "Birja reyestri, haftalik: sotuvchining ketma-ket ikki haftadagi narx o‘zgarishi r = 100 × (yangi / eski − 1). "
        "Har mahsulot, hafta va yo‘nalish uchun |r| ≥ min_move_pct bo‘lgan, eng katta va eng kichik r farqi "
        "≤ max_spread_pp bo‘lgan eng ko‘p sotuvchili oyna guruh sifatida olinadi (tenglikda median |r| kattasi, so‘ng "
        "INN lar leksikografik tartibi). Nazorat — o‘sha haftada yaroqli o‘zgarishi bor qolgan sotuvchilar; nomzodlar "
        "nazoratga kirmaydi. d = guruh medianasi − nazorat medianasi (foiz punkti). Qamrov — yaroqli juftli "
        f"sotuvchilar / oldingi {EXPECTED_WINDOW_WEEKS} haftada faol sotuvchilar. Natija: guruhga xos siljish, "
        "nazoratda ham o‘xshash siljish, "
        "taqqoslash yetishmaydi yoki nazoratdan yetarli farq yo‘q. Haftalik ma’lumot bir haftadagi bir xil "
        "yo‘nalishdagi siljishni ko‘rsatadi, bir vaqtda qilingan harakatni emas. Faqat to‘liq haftalar hisoblanadi "
        "(hafta boshi + 6 kun ≤ date_to; 2-versiya). Natija — tahlilchi uchun yo‘nalish, kelishuv isboti emas."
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
        "weeks": WEEKS_UZ,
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

RESIDUAL_CORRELATION = MethodInfo(
    method_id=RESIDUAL_METHOD_ID,
    version=RESIDUAL_METHOD_VERSION,
    description_uz=(
        "Birja reyestri, haftalik: birlikning ketma-ket haftalardagi log o‘zgarishi minus o‘sha haftadagi barcha "
        "birliklar o‘zgarishlarining medianasi (bozor harakati) — qoldiq. Kamida min_overlap umumiy haftasi bo‘lgan "
        "har bir juft uchun qoldiqlar Pearson korrelyatsiyasi. Aylanma siljish testi: ikkinchi qator umumiy haftalarda "
        "1..n−1 pozitsiyaga aylantiriladi. Aniq p = (1 + ρ_k ≥ ρ bo‘lgan siljishlar) / (1 + siljishlar); "
        "p = 1 − Φ((ρ − o‘rtacha ρ_k) / sd ρ_k) — siljish nolli taqsimotining normal yaqinlashuvi. Mahsulot ichida "
        "p bo‘yicha Benjamini–Hochberg; q ≤ fdr, ρ > 0 va aniq p ≤ fdr bo‘lsa belgilanadi. Natija — statistik "
        "o‘xshashlik, aloqa emas."
    ),
    parameters={
        "min_overlap": 26,
        "permutations": 499,
        "fdr": 0.05,
        "min_market_units": RESIDUAL_MIN_MARKET_UNITS,
        "max_units_per_product": RESIDUAL_MAX_UNITS,
        "test": "one-sided circular shift (exact rank and normal approximation of the shift null), seed per product",
        "weeks": WEEKS_UZ,
    },
    requirements={
        "consecutive_weeks": "Faqat ketma-ket haftalar orasidagi o‘zgarishlar; uzilish orqali hisoblanmaydi.",
        "market_move": f"Haftada kamida {RESIDUAL_MIN_MARKET_UNITS} ta birlik o‘zgarishi bo‘lishi kerak.",
        "overlap": "Juftda kamida min_overlap umumiy hafta bo‘lishi kerak.",
    },
)

REPEATED_PARALLEL = MethodInfo(
    method_id=PARALLEL_METHOD_ID,
    version=PARALLEL_METHOD_VERSION,
    description_uz=(
        "Haftalik sinxronlik hodisalaridan (exchange_weekly_sync, o‘sha chegaralar) guruhga xos siljishlar epizodlari: "
        "bir mahsulot va yo‘nalishda ketma-ket haftalar, har hafta guruhi oldingisi bilan kamida min_group birlikni "
        "baham ko‘radi. Keyingi epizod oldingisini takrorlaydi, agar u repeat_window_weeks ichida boshlansa, kamida "
        "min_group umumiy birlik bo‘lsa va oralig‘ida kamida bitta kuzatilgan signalsiz hafta bo‘lsa (umumiy "
        "birliklardan kamida min_group tasining yaroqli o‘zgarishi bor, ular hech bir guruhga xos hodisada yo‘q)."
    ),
    parameters={
        "min_move_pct": _T.min_move,
        "max_spread_pp": _T.max_spread,
        "min_group": _T.min_group,
        "min_control": _T.min_control,
        "min_gap_pp": _T.min_gap,
        "repeat_window_weeks": 8,
        "weeks": WEEKS_UZ,
    },
    requirements={
        "quiet_week": "Epizodlar orasida kamida bitta kuzatilgan signalsiz hafta; ma’lumot yo‘q haftalar hisoblanmaydi.",
        "group": f"Kamida {_T.min_group} ta mustaqil birlik bir yo‘nalishda siljigan bo‘lishi kerak.",
    },
)

METHODS: list[MethodInfo] = [EXCHANGE_WEEKLY_SYNC, RESIDUAL_CORRELATION, REPEATED_PARALLEL, RETAIL_DAILY_SYNC]
METHODS_BY_ID = {m.method_id: m for m in METHODS}
