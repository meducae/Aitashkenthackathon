"""Regulatory product registries (directive 04). Tables: xray/db/schema/reg.py. Verified sources (2026-12-02):
  * Registry A `exchange_listed`: Presidential resolution PQ-3386 of 14.11.2017 (lex.uz/uz/docs/3409608), the annex
    list of goods that monopolies and enterprises with >= 50 % state ownership sell on the domestic market only through
    exchange trading. Newest edition seen 28.12.2024; 38 positions, position 13 expired on 01.01.2025.
  * Registry B `essential_goods`: Cabinet of Ministers resolution No. 716 of 19.12.2022 (lex.uz/uz/mact/-6321693),
    Annex 1 "Ijtimoiy ahamiyatga ega mahsulotlar ro‘yxati", 10 goods (edition 29.03.2024). Point 3 of the Nizom
    approved by the resolution defines a sharp price swing: a 30-day rise to at least the Central Bank base rate.
Entries are parsed from the stored legal text of each version, never hard-coded; counts come from the text.

Endpoints (/api/v1), permission market.read unless stated:
  GET  /regulatory/registries                       list[RegistryOut]
  GET  /regulatory/products?registry_id=&as_of=     list[EntryOut] in force on `as_of` (default today)
  GET  /regulatory/documents                        list[DocumentOut] with versions (URL, retrieved, sha256, edition)
  GET  /regulatory/requirements                     list[RequirementOut] (e.g. sharp_price_swing_30d)
  GET  /regulatory/reference-rates?rate_id=         list[ReferenceRateOut] (e.g. the CBU base rate history)
  POST /regulatory/documents/{slug}/refresh         -> JobRef (regulatory.manage; network must be allowed)
  POST /regulatory/entries/{id}/products            map an entry to analytical products (regulatory.manage)"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from xray.core.schemas import ApiModel, DecimalStr, Provenance


class DocumentVersionOut(ApiModel):
    id: str
    edition_date: date | None
    retrieved_at: datetime
    url: str
    sha256: str
    status: Literal["current", "superseded"]
    amendments: list[dict[str, str]]


class DocumentOut(ApiModel):
    slug: str
    # Uzbek Latin. title_basis: source (lex.uz's own Uzbek Latin text of the act, apostrophes typeset) or
    # transliteration (the official title converted letter by letter when no Latin page is stored; screens mark it).
    title: str
    # The official title verbatim (lex.uz, Uzbek Cyrillic): evidence, shown as "Manbada: «…»". Always set by this
    # server; the defaults keep clients and fixtures written before these fields valid.
    source_title: str | None = None
    title_basis: Literal["source", "transliteration"] | None = None
    doc_type: str
    number: str
    adopted_on: date
    issuer: str
    url: str
    versions: list[DocumentVersionOut]


class EntryCoverage(ApiModel):
    dataset_id: str
    data_class: Provenance
    label: str
    period_start: date | None = None  # first and last observation date of the entry's products in the dataset
    period_end: date | None = None


class ExchangeCheck(ApiModel):
    """What the public exchange shows for an exchange_listed entry, from obs.exchange_coverage of the current snapshot
    (contract 2.4.0): observed (exchange prices stored), listed_no_prices (active contracts on the newest complete
    uzex.uz listing, no price stored) or no_public_exchange_data (none on that listing under our name rules, no price).
    """

    status: Literal["observed", "listed_no_prices", "no_public_exchange_data"]
    checked_on: date
    contracts_listed: int | None  # None: no complete listing stored (unknown, not 0)
    note_uz: str


class EntryOut(ApiModel):
    id: str
    registry_id: Literal["exchange_listed", "essential_goods"]
    position: str
    official_name: str
    name_uz: str | None
    name_uzc: str | None
    name_ru: str | None
    classification_code: str | None
    applicability: Literal["wholesale", "retail", "both"]
    units: list[str]
    footnotes: list[str]
    status: Literal["verified_from_source", "team_list_unverified", "expired", "superseded"]
    effective_from: date | None
    effective_to: date | None
    document_slug: str
    edition_date: date | None
    product_ids: list[str]  # mapped analytical products (confirmed mappings only)
    # Datasets in the current snapshot that cover this entry, one item per (dataset, data class). The web shows
    # observed-family classes as coverage and synthetic_evaluation only in synthetic evaluation mode, with its label.
    coverage: list[EntryCoverage]
    # exchange_listed entries only; None when the snapshot has no check for every mapped product
    exchange_check: ExchangeCheck | None = None


class RegistryOut(ApiModel):
    id: Literal["exchange_listed", "essential_goods"]
    name_uz: str
    description_uz: str
    document_slug: str
    entries_in_force: int  # counted from the stored text, never hard-coded


class ReferenceRateOut(ApiModel):
    rate_id: str  # cbu_base_rate
    value: DecimalStr  # percent per year
    effective_from: date
    effective_to: date | None
    source_url: str
    retrieved_at: datetime
    sha256: str | None


class RequirementOut(ApiModel):
    code: str
    clause: str
    description_uz: str
    parameters: dict[str, str | int | float]
    status: Literal["verified_from_source", "interpretation_needs_review"]
    document_slug: str
