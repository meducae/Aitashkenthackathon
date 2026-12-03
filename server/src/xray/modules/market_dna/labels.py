"""Uzbek labels of the Market DNA parameters (the single source: the estimator and the API both read it)."""

from __future__ import annotations

PARAMETER_LABELS: dict[str, str] = {
    "observation_coverage": "Kuzatuv qamrovi",
    "price_change_frequency": "Narx o‘zgarish chastotasi",
    "bound_change_frequency": "E’lon qilingan chegaraning o‘zgarish chastotasi",
    "median_positive_change": "O‘sishlar medianasi",
    "median_negative_change": "Pasayishlar medianasi",
    "median_unchanged_duration": "O‘zgarmagan narx davomiyligi (Kaplan–Meier medianasi)",
    "volatility": "O‘zgaruvchanlik (Δlog standart og‘ishi)",
    "upward_episodes": "Ketma-ket o‘sish epizodlari",
    "structural_change_frequency": "Tuzilmaviy o‘zgarishlar chastotasi",
    "price_level_dispersion": "Narx darajasi tarqoqligi (robust)",
    "level_vs_benchmark": "Benchmarkka nisbatan narx darajasi",
    "implied_price_duration": "Narx davomiyligi (chastotadan)",
    "small_change_share": "Kichik o‘zgarishlar ulushi (|Δ| < 1 %)",
    "round_price_share": "Yaxlit narxlar ulushi (fokal nuqtalar)",
    "fx_long_run": "USD/UZS: uzoq muddatli ta’sir (Σβ)",
    "fx_response_lag": "USD/UZS: javob lagi",
    "fx_asymmetry": "USD/UZS: assimetriya (o‘sish − pasayish)",
    "wholesale_long_run": "Ulgurji narx: uzoq muddatli ta’sir (Σβ)",
    "wholesale_response_lag": "Ulgurji narx: javob lagi",
    "wholesale_asymmetry": "Ulgurji narx: assimetriya (o‘sish − pasayish)",
    "independent_competitors": "Kuzatilgan mustaqil raqobatchilar",
    "residual_similarity": "Qoldiq harakatlar o‘xshashligi (mediana r)",
    "lead_lag": "Yetakchilik lagi (benchmarkka nisbatan)",
    "dispersion_change": "Raqobatchilar narx tarqoqligining o‘zgarishi",
    "same_owner_entities": "Bir egaga tegishli boshqa birliklar",
    "branch_deviation": "Egasining boshqa birliklariga nisbatan narx",
    "centralized_change_share": "Egasining birliklari bilan bir vaqtdagi o‘zgarishlar ulushi",
    "local_competitors_observed": "Hududda kuzatilgan mustaqil raqobatchilar",
    "local_relative_position": "Hududiy benchmarkka nisbatan narx",
}


def label_for(parameter_id: str) -> str:
    return PARAMETER_LABELS.get(parameter_id, parameter_id)
