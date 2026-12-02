"""Public (anonymous) read API for the landing page: observed data only, aggregated, attributed.

Owner: session `landing` (module `public`). Endpoints (/api/v1), no authentication, rate-limited per client IP,
computed over the current snapshot through the analytics services and cached per snapshot_id:
  GET /public/highlights          PublicHighlights
  GET /public/registry-coverage   PublicRegistryCoverage   Registry B (Cabinet resolution 716, Annex 1)
  GET /public/simulation-teaser   PublicSimulationTeaser, or 204 when no calibrated run exists

Rules:
- Highlights and coverage use observed classes only (observed_public, aggregated_observations). synthetic_evaluation
  never appears on a public endpoint; simulation_output appears only in the teaser, with its label.
- No seller names or codes: series are aggregated across sellers (median), with the seller count.
- Every item states its observation period and its source URL (uzex.uz requires a link to www.uzex.uz).
- An item without data is left out; the landing renders only what is returned (no placeholders).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from xray.contracts.results import AnalyticResult
from xray.core.schemas import ApiModel, Provenance

PublicHighlightKind = Literal["headline", "sugar_daily_range", "usd_uzs"]


class PublicHighlight(ApiModel):
    kind: PublicHighlightKind
    title_uz: str
    data_class: Provenance  # observed_public or aggregated_observations only
    data_class_label: str  # e.g. "Kuzatilgan · ochiq manba"
    period_start: date
    period_end: date
    source_label: str  # "uzex.uz", "O‘zbekiston Respublikasi Markaziy banki (cbu.uz)"
    source_url: str
    # "headline": the number is result.facts[0] (value, unit, label); series kinds: the table "series" of the
    # observations contract (period, value or value_min/value_max, observations, entities).
    result: AnalyticResult


class PublicHighlights(ApiModel):
    snapshot_id: str
    generated_at: datetime
    items: list[PublicHighlight]


class PublicRegistryItem(ApiModel):
    entry_id: str
    position: int  # the item number in Annex 1
    name_uz: str
    # observed: an observed-class dataset in the current snapshot covers the entry
    coverage: Literal["observed", "not_observed"]
    datasets: list[str]  # labels of the covering observed datasets
    latest_observation: date | None


class PublicRegistryCoverage(ApiModel):
    registry_id: str  # essential_goods
    title_uz: str
    legal_basis: str  # the resolution, its annex and the verified edition
    source_url: str  # lex.uz
    snapshot_id: str
    items: list[PublicRegistryItem]


class PublicSimulationTeaser(ApiModel):
    data_class: Literal["simulation_output"]
    label_uz: str  # "Simulyatsiya natijasi — kuzatuv emas"
    run_id: str
    scenario_label: str
    calibration_targets: list[str]  # the observed targets the run was calibrated against, by name and period
    result: AnalyticResult  # price paths as the table "series"; consumer impact as facts
