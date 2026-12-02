"""Read access to the observation layer (`obs.*`) for screens that show observed series as they are: product pages
(wholesale exchange ranges and quotes, retail averages, district prices) and economic factors (CBU USD/UZS, base rate).

Owner: session `data` (module `observations`). Endpoints (/api/v1), permission market.read:
  GET /observations/datasets?product_id=        list of datasets covering a product, with price types and frequency
  GET /observations/series   ObservationSeriesRequest -> AnalyticResult
  GET /observations/factors  FactorSeriesRequest     -> AnalyticResult

One response = one dataset, one product_key, one price type, one frequency, one data class. A screen that shows
wholesale and retail dynamics calls once per series and draws them side by side; nothing is averaged across
datasets, price types or classes. Units come from the source (`price_unit_label`) or are stated as unknown
("birlik ko‘rsatilmagan"); none is assumed. Result tables: period, value (or min/max columns for range series),
observations, entities; lineage via source_refs (observation ids capped)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from xray.contracts.analytics import StrictModel


class ObservationSeriesRequest(StrictModel):
    dataset_id: str
    product_key: str | None = None
    product_id: str | None = None  # registry-level product: one series per product_key is returned as tables
    price_type: str
    entity_id: str | None = None  # None: product level (median across entities, entity count stated)
    freq: Literal["day", "week", "month"] | None = (
        None  # None: the dataset's own frequency; never finer than it
    )
    date_from: date | None = None
    date_to: date | None = None


class FactorSeriesRequest(StrictModel):
    factor_id: str  # usd_uzs | cbu_base_rate | ...
    dataset_id: str | None = (
        None  # default: the observed official source (e.g. cbu_rates); synthetic never default
    )
    date_from: date | None = None
    date_to: date | None = None
    freq: Literal["day", "week", "month"] = "day"
    limit: int = Field(default=2000, ge=1, le=20000)
