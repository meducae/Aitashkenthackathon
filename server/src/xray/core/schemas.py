"""Shared API schema building blocks. Field names are snake_case on the wire. Exact money is a decimal string
(`DecimalStr`); statistical values are numbers. Every analytical response carries `DataContext` so the UI can always
say which dataset, which snapshot and which provenance a number came from."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

T = TypeVar("T")

DecimalStr = Annotated[Decimal, PlainSerializer(lambda v: format(v, "f"), return_type=str, when_used="json")]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True, ser_json_inf_nan="null")


class Provenance(StrEnum):
    """Where observations come from. Analyses never mix provenance classes inside one group, control or baseline."""

    real_public = "real_public"  # published by an official or public source (SIAT, CBU, uzex.uz monitoring)
    organizer_fictional = (
        "organizer_fictional"  # hackathon sample: realistic format, invented entities and prices
    )
    synthetic_evaluation = "synthetic_evaluation"  # team-generated scenarios with a sealed ground-truth table
    authorized_private = (
        "authorized_private"  # data received under an authorization (fiscal, FAIR PRICE exports)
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
