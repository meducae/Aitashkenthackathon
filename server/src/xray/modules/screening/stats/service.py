"""Service functions of this sub-package: fn(ctx: AnalyticsContext, req: <Request>) -> AnalyticResult.
Export every implemented service name in __all__ (see xray.contracts.analytics.SERVICES)."""

from xray.modules.screening.stats.anomalies import detect_anomalies
from xray.modules.screening.stats.structural import detect_structural_changes

__all__: list[str] = ["detect_anomalies", "detect_structural_changes"]
