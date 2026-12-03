"""Shared API schema building blocks. Field names are snake_case on the wire. Exact money is a decimal string
(`DecimalStr`); statistical values are numbers. Every analytical response carries `DataContext` so the UI can always
say which dataset, which snapshot and which provenance a number came from."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

T = TypeVar("T")

DecimalStr = Annotated[Decimal, PlainSerializer(lambda v: format(v, "f"), return_type=str, when_used="json")]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True, ser_json_inf_nan="null")


class Provenance(StrEnum):
    """Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.

    Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
    aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
    synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
    as calibration targets or parameters, with lineage."""

    observed_public = (
        "observed_public"  # published by an official or public source (uzex.uz monitoring, CBU rates)
    )
    observed_authorized = (
        "observed_authorized"  # received under an authorization (fiscal, FAIR PRICE exports)
    )
    aggregated_observations = (
        "aggregated_observations"  # averages over many sellers (SIAT 3780, narxtahlil districts)
    )
    estimated_parameters = "estimated_parameters"  # outputs of Market DNA, price explanation, calibration
    synthetic_evaluation = "synthetic_evaluation"  # the organizer registry and team-generated test scenarios
    simulation_output = "simulation_output"  # produced by the market simulation engine


DataClass = Provenance

DATA_CLASS_LABELS_UZ: dict[str, str] = {
    "observed_public": "Kuzatilgan · ochiq manba",
    "observed_authorized": "Kuzatilgan · ruxsatli",
    "aggregated_observations": "Agregat kuzatuv",
    "estimated_parameters": "Baholangan",
    "synthetic_evaluation": "Sintetik baholash",
    "simulation_output": "Simulyatsiya",
}
OBSERVED_FAMILY = frozenset({"observed_public", "observed_authorized", "aggregated_observations"})


def is_demo_dataset(dataset_id: str, provenance: str) -> bool:
    """README decision 53: a generated demo dataset. Its id starts with demo_ or ends with _demo (the snapshot builder's
    demo stage refuses any other id: warehouse/build/demo.py validate), and it is never observed data."""
    return str(provenance) not in OBSERVED_FAMILY and (
        dataset_id.startswith("demo_") or dataset_id.endswith("_demo")
    )


class DataContext(ApiModel):
    dataset_id: str
    dataset_label: str
    provenance: Provenance
    snapshot_id: str | None = None
    coverage_start: date | None = None
    coverage_end: date | None = None
    as_of: datetime | None = None
    notes: list[str] = Field(default_factory=list)
    # README decision 53: True when the dataset is a generated demo dataset (class synthetic_evaluation, listed in
    # the snapshot's meta.dataset_demo); screens show the "Namuna ma'lumot" badge. Never true for observed data.
    demo: bool = False

    @model_validator(mode="after")
    def _demo_from_dataset(self) -> DataContext:
        # Set here from the dataset, so no module's context can leave a demo dataset unbadged.
        if not self.demo and is_demo_dataset(self.dataset_id, self.provenance):
            self.demo = True
        return self


class Page(ApiModel, Generic[T]):
    items: list[T]
    total: int | None = None
    limit: int
    offset: int = 0
    next_cursor: str | None = None


class Eligibility(ApiModel):
    """Whether a calculation's prerequisites hold, and why not when they do not."""

    eligible: bool
    reasons: list[str] = Field(default_factory=list)
    requirements: dict[str, str] = Field(default_factory=dict)


class Problem(ApiModel):
    type: str
    title: str
    status: int
    detail: str
    code: str
    request_id: str | None = None


class JobRef(ApiModel):
    job_id: str
    status: str
    kind: str
