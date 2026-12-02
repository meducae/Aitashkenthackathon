"""Public (anonymous) read API for the landing page: observed data only, aggregated, attributed.

Owner: session `landing` (module `public`). Endpoints (/api/v1), no authentication, rate-limited per client IP,
computed over the current snapshot through the analytics services and cached per snapshot_id:
  GET /public/highlights          PublicHighlights
  GET /public/registry-coverage   PublicRegistryCoverage   Registry B (Cabinet resolution 716, Annex 1)
  GET /public/simulation-teaser   PublicSimulationTeaser, or 204 when no calibrated run exists
  GET /public/evidence/{number_id}        PublicEvidence: how one shown number was computed, from which rows
  GET /public/evidence/{number_id}/pack   the same as a zip (rows.csv, sources.csv, method.json)

Rules:
- Highlights and coverage use observed classes only (observed_public, aggregated_observations). synthetic_evaluation
  never appears on a public endpoint; simulation_output appears only in the teaser, with its label.
- No seller names or codes: series are aggregated across sellers (median), with the seller count.
- Every item states its observation period and its source URL (uzex.uz requires a link to www.uzex.uz).
- An item without data is left out; the landing renders only what is returned (no placeholders).
- Current numbers: an item states `as_of`, its series' latest observation. It is `stale` when that is older than twice
  the source's expected cadence plus 7 days at the snapshot's build date (one missed publication and a week of
  publication lag). A stale item is history: never the headline.
- Proof: every shown number has a stable `number_id` (per definition, not per snapshot). Its evidence lists the source
  files (URL, retrieval time, sha256), the exact rows (file and line), the formula and the method version, and the
  shown string with its precision; `xray verify <number_id>` recomputes it from the stored raw files.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from xray.contracts.results import AnalyticResult
from xray.core.schemas import ApiModel, Provenance

PublicHighlightKind = Literal["headline", "sugar_daily_range", "usd_uzs", "exchange_quote", "cbu_base_rate"]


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
    number_id: str | None = None  # the item's shown number: GET /public/evidence/{number_id}, `xray verify`
    shown: str | None = None  # that number exactly as the landing prints it (PublicEvidence.shown)
    as_of: date | None = None  # the series' latest observation ("holati")
    stale: bool = False  # older than 2 × expected_cadence + 7 days at PublicHighlights.freshness_date
    expected_cadence: str | None = None  # the source's ISO 8601 cadence (P1D, P7D, P1M)


class PublicHighlights(ApiModel):
    snapshot_id: str
    generated_at: datetime
    items: list[PublicHighlight]
    freshness_date: date | None = (
        None  # staleness is judged at this date: the snapshot's build date (Tashkent)
    )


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


class PublicEvidenceSource(ApiModel):
    """One stored raw file the number was read from."""

    file_sha256: str
    file_name: str
    bytes: int | None
    url: str | None  # the page or file as fetched; None for a file registered from a path
    retrieved_at: datetime | None
    source_label: str


class PublicEvidenceRow(ApiModel):
    """One observation used, with its lineage: the raw file (sha256) and the line the adapter read it from."""

    role: Literal["start", "end", "value", "context"]
    observation_id: str
    obs_date: date
    label: str  # the product or factor as published
    value: Decimal
    unit: str
    file_sha256: str
    url: str | None
    line: int  # the adapter's line: a CSV file's own line (header = 1); an HTML table's data row (first = 1)


class PublicEvidence(ApiModel):
    number_id: str
    title_uz: str
    snapshot_id: str
    computed_at: datetime
    data_class: Provenance
    value: Decimal  # the exact computed value
    shown: str  # exactly as the landing shows it
    precision: int  # decimals in `shown`; `xray verify` compares at this precision
    unit: str
    formula: str
    method_id: str
    method_version: str
    window_start: date | None
    window_end: date | None
    as_of: date
    stale: bool
    sources: list[PublicEvidenceSource]
    rows: list[PublicEvidenceRow]
    limitations: list[str]
    verify_command: str  # "xray verify <number_id>"
