"""Seeding the international benchmark's operational state from reviewed files: match definitions with their curated
decisions (reference/matches.json), VAT rates with their legal source (reference/vat.json) and the World Bank PPP
factors from the committed document (data/reference/intl/). Idempotent: a definition or record already stored (same
content hash) is skipped, and a match an analyst has decided is never re-decided by a seed."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, select
from sqlalchemy.dialects.postgresql import insert

from xray.db.schema import intl as t
from xray.modules.intl import units

REFERENCE = Path(__file__).parent / "reference"
PPP_DOCUMENT = "intl/wb-pa-nus-prvt-pp-2026-12-03.json"
PPP_SOURCE_URL = (
    "https://api.worldbank.org/v2/country/UZB;KAZ;KGZ;RUS;TJK/indicator/PA.NUS.PRVT.PP"
    "?format=json&date=2017:2025&per_page=100"
)
PPP_RETRIEVED = date(2026, 12, 3)
PPP_NOTE = (
    "Jahon banki WDI (manba: International Comparison Program). Uy xo‘jaliklari va NPISH yakuniy iste’mol xarajatlari "
    "uchun XTD (PPP) koeffitsienti, milliy valyuta / xalqaro dollar. 2021-yildan keyingi yillar ICP ekstrapolyatsiyasi "
    "bo‘lishi mumkin: hujjat buni qiymat bo‘yicha ko‘rsatmaydi. Litsenziya: CC BY 4.0 (Jahon banki ma’lumot shartlari)."
)
ISO3 = {"UZB": "UZ", "KAZ": "KZ", "KGZ": "KG", "RUS": "RU", "TJK": "TJ"}
_NAMESPACE = uuid.UUID("6f1c9a52-7d4e-4b8a-9c3f-2e5d8a1b0c47")  # match ids: uuid5 of the definition hash

DEFINITION_FIELDS = (
    "source_id", "country", "foreign_item", "foreign_unit", "product_id", "domestic_dataset_id",
    "domestic_spec_label", "domestic_price_type", "comparison_unit", "basis_uz", "spec_notes",
)  # fmt: skip


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def definition_sha256(definition: dict[str, Any]) -> str:
    return canonical_sha256({k: definition[k] for k in DEFINITION_FIELDS})


def match_id(definition_hash: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, definition_hash)


def load_reference(name: str, reference: Path = REFERENCE) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((reference / name).read_text(encoding="utf-8"))
    return data


@dataclass
class SeedReport:
    matches_added: int = 0
    decisions_added: int = 0
    vat_added: int = 0
    ppp_added: int = 0
    skipped: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "matches_added": self.matches_added,
            "decisions_added": self.decisions_added,
            "vat_added": self.vat_added,
            "ppp_added": self.ppp_added,
            "skipped": self.skipped,
        }


def seed_matches(conn: Connection, definitions: list[dict[str, Any]], report: SeedReport) -> None:
    for d in definitions:
        sha = definition_sha256(d)
        mid = match_id(sha)
        exists = conn.execute(select(t.product_matches.c.id).where(t.product_matches.c.id == mid)).first()
        if exists:
            continue
        conn.execute(
            t.product_matches.insert().values(
                id=mid,
                **{k: d[k] for k in DEFINITION_FIELDS},
                item_key=units.item_key(d["foreign_item"]),
                origin="curated",
                definition_sha256=sha,
            )
        )
        conn.execute(
            t.match_decisions.insert().values(
                match_id=mid, decision=d["decision"], reason_uz=d["decision_reason_uz"], origin="curated"
            )
        )
        report.matches_added += 1
        report.decisions_added += 1


def seed_vat(conn: Connection, rates: list[dict[str, Any]], report: SeedReport) -> None:
    for r in rates:
        sha = canonical_sha256(r)
        stmt = (
            insert(t.vat_rates)
            .values(
                id=uuid.uuid5(_NAMESPACE, "vat:" + sha),
                country=r["country"],
                scope=r["scope"],
                rate=r["rate"],
                product_ids=r["product_ids"],
                effective_from=date.fromisoformat(r["effective_from"]) if r["effective_from"] else None,
                status=r["status"],
                legal_reference=r["legal_reference"],
                source_url=r["source_url"],
                quote=r["quote"],
                document_sha256=r["document_sha256"],
                retrieved_on=date.fromisoformat(r["retrieved_on"]) if r["retrieved_on"] else None,
                note_uz=r["note_uz"],
                content_sha256=sha,
            )
            .on_conflict_do_nothing(index_elements=["content_sha256"])
            .returning(t.vat_rates.c.id)
        )
        report.vat_added += len(conn.execute(stmt).all())


def parse_ppp_document(data: bytes) -> tuple[str, str, list[tuple[str, int, float]]]:
    """(indicator id, indicator label, [(country, year, value)]) from a World Bank API v2 JSON answer; null values are
    not factors and are left out."""
    body = json.loads(data.decode("utf-8"))
    if not (isinstance(body, list) and len(body) == 2 and isinstance(body[1], list)):
        raise ValueError("World Bank API javobi kutilgan [meta, rows] shaklida emas")
    indicator_id = indicator_label = ""
    rows: list[tuple[str, int, float]] = []
    for item in body[1]:
        indicator_id, indicator_label = item["indicator"]["id"], item["indicator"]["value"]
        country = ISO3.get(item.get("countryiso3code") or "")
        if country is None or item.get("value") is None:
            continue
        rows.append((country, int(item["date"]), float(item["value"])))
    return indicator_id, indicator_label, rows


def seed_ppp(conn: Connection, path: Path, report: SeedReport) -> None:
    if not path.is_file():
        report.skipped.append(f"PPP hujjati topilmadi: {path.name}")
        return
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    indicator_id, indicator_label, rows = parse_ppp_document(data)
    for country, year, value in rows:
        stmt = (
            insert(t.ppp_factors)
            .values(
                id=uuid.uuid5(_NAMESPACE, f"ppp:{sha}:{country}:{year}"),
                country=country,
                year=year,
                value=value,
                indicator_id=indicator_id,
                indicator_label=indicator_label,
                source_url=PPP_SOURCE_URL,
                document_name=path.name,
                document_sha256=sha,
                retrieved_on=PPP_RETRIEVED,
                note_uz=PPP_NOTE,
            )
            .on_conflict_do_nothing(index_elements=["document_sha256", "country", "year"])
            .returning(t.ppp_factors.c.id)
        )
        report.ppp_added += len(conn.execute(stmt).all())


def seed(conn: Connection, reference_dir: Path, reference: Path = REFERENCE) -> SeedReport:
    """Everything above, in one transaction of the caller's connection. `reference_dir` is settings.reference_dir."""
    report = SeedReport()
    seed_matches(conn, load_reference("matches.json", reference)["matches"], report)
    seed_vat(conn, load_reference("vat.json", reference)["rates"], report)
    seed_ppp(conn, reference_dir / PPP_DOCUMENT, report)
    return report
