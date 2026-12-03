"""Service functions of this sub-package: fn(ctx: AnalyticsContext, req: <Request>) -> AnalyticResult, except
detection_methods, which returns list[MethodOut] (metadata, not data; it reads no snapshot and accepts ctx=None).
Export every implemented service name in __all__ (see xray.contracts.analytics.SERVICES)."""

from xray.modules.screening.stats.anomalies import detect_anomalies
from xray.modules.screening.stats.benchmarks import market_benchmarks
from xray.modules.screening.stats.contamination import data_contamination
from xray.modules.screening.stats.context import economic_context
from xray.modules.screening.stats.forecast import forecast_prices
from xray.modules.screening.stats.indicators import rolling_indicators
from xray.modules.screening.stats.limitations import analysis_limitations, detection_methods
from xray.modules.screening.stats.shocks import market_shock_indicators
from xray.modules.screening.stats.structural import detect_structural_changes

__all__: list[str] = [
    "analysis_limitations",
    "data_contamination",
    "detect_anomalies",
    "detect_structural_changes",
    "detection_methods",
    "economic_context",
    "forecast_prices",
    "market_benchmarks",
    "market_shock_indicators",
    "rolling_indicators",
]
