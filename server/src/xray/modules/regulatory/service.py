"""Regulatory registries in PostgreSQL (`reg.*`): loading stored legal text and serving it.

Loading is idempotent. A page whose legal text (content hash) is unchanged reuses its stored version; a changed text
adds a version (reg.document_versions is append-only, so "current" is derived when read, never updated). Entries are
parsed from the newest official edition; the names in other languages come from pages of the same edition only.
Registry counts are never written anywhere: they are counted from reg.entries when asked.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Connection, and_, select, text, update
from sqlalchemy.dialects.postgresql import insert

from xray.contracts.regulatory import (
    DocumentOut,
    DocumentVersionOut,
    EntryCoverage,
    EntryOut,
    ExchangeCheck,
    RegistryOut,
    RequirementOut,
)
from xray.core.errors import NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.objectstore import LocalObjectStore
from xray.core.timeutil import tashkent_today, utcnow
from xray.db.schema import reg
from xray.modules.regulatory import lexuz
from xray.modules.regulatory.documents import (
    DOCUMENTS,
    MAPPINGS,
    REGISTRIES,
    RegistrySpec,
)
from xray.modules.regulatory.reference import Reference, StoredPage, StoredRates, parse_rate_workbook
from xray.modules.sources import products as catalog
from xray.modules.sources.labels import transliterate, typeset_apostrophes
from xray.settings import get_settings

REQUIREMENT_CODE = "sharp_price_swing_30d"
REQUIREMENT_CLAUSE = "716-son qaror bilan tasdiqlangan Nizomning 3-bandi"
CURATED = "team_curated_v1"


@dataclass
class PageBytes:
    page: StoredPage
    data: bytes


@dataclass
class RateBytes:
    rates: StoredRates
    data: bytes
    page_data: bytes


def pages_from_reference(ref: Reference) -> tuple[list[PageBytes], list[RateBytes]]:
    pages = [PageBytes(p, ref.read(p.path, p.sha256)) for p in ref.pages]
    rates = [
        RateBytes(r, ref.read(r.path, r.sha256), (ref.directory / r.page_path).read_bytes())
        for r in ref.rates
    ]
    return pages, rates


# ------------------------------------------------------------------------------------------------------------ load
def _iso(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _document_id(conn: Connection, slug: str, title: str) -> UUID:
    spec = next(d for d in DOCUMENTS if d.slug == slug)
    stmt = insert(reg.documents).values(
        id=uuid7(),
        slug=slug,
        title=title,
        doc_type=spec.doc_type,
        number=spec.number,
        adopted_on=spec.adopted_on,
        issuer=spec.issuer,
        url=spec.url,
        language=spec.language,
    )
    stmt = stmt.on_conflict_do_update(index_elements=["slug"], set_={"title": title, "url": spec.url})
    conn.execute(stmt)
    return conn.execute(select(reg.documents.c.id).where(reg.documents.c.slug == slug)).scalar_one()


def _notes(page: StoredPage) -> dict[str, Any]:
    return {
        "page_key": page.key,
        "language": page.language,
        "role": page.role,
        "edition_query": page.edition_query,
        "content_sha256": page.content_sha256,
        "final_url": page.final_url,
        "bytes": page.bytes,
    }


def _version(
    conn: Connection, store: LocalObjectStore, document_id: UUID, item: PageBytes
) -> tuple[UUID, bool]:
    """The version row for this page: reused when the legal text is unchanged, appended otherwise."""
    page = item.page
    rows = conn.execute(
        select(
            reg.document_versions.c.id, reg.document_versions.c.sha256, reg.document_versions.c.notes
        ).where(reg.document_versions.c.document_id == document_id)
    ).all()
    for row in rows:
        notes = json.loads(row.notes) if row.notes else {}
        if row.sha256 == page.sha256 or (
            notes.get("page_key") == page.key and notes.get("content_sha256") == page.content_sha256
        ):
            return row.id, False
    stored = store.put_bytes(item.data)
    lines = lexuz.html_to_lines(item.data.decode("utf-8"))
    info = lexuz.page_info(lines)
    version_id = uuid7()
    conn.execute(
        reg.document_versions.insert().values(
            id=version_id,
            document_id=document_id,
            edition_date=_iso(page.edition_date),
            retrieved_at=datetime.fromisoformat(page.retrieved_at),
            url=page.url,
            sha256=page.sha256,
            storage_key=stored.key,
            parser_version=lexuz.PARSER_VERSION,
            status="superseded" if page.edition_query else "current",
            amendments=[p.as_dict() for p in info.publications],
            notes=json.dumps(_notes(page), ensure_ascii=False),
        )
    )
    return version_id, True


@dataclass
class LoadedPage:
    page: StoredPage
    version_id: UUID
    lines: list[str]


def _newest(
    pages: list[LoadedPage], document: str, language: str, *, current: bool = True
) -> LoadedPage | None:
    candidates = [
        p
        for p in pages
        if p.page.document == document
        and p.page.language == language
        and (p.page.edition_query is None) == current
    ]
    candidates.sort(key=lambda p: (p.page.edition_date or "", p.page.retrieved_at), reverse=True)
    return candidates[0] if candidates else None


def _same_edition(a: LoadedPage | None, b: LoadedPage | None) -> bool:
    return a is not None and b is not None and a.page.edition_date == b.page.edition_date


def _wording_date(note: str | None) -> date | None:
    """Date of the act that gave the list its current wording, e.g. '2024 йил 11 сентябрдаги ПФ-139' -> 2024-09-11."""
    if not note:
        return None
    m = re.search(r"(\d{4}) йил (\d{1,2}) ([а-яёўқғҳ]+)", note)
    if m:
        for stem, month in lexuz.UZC_MONTHS.items():
            if m.group(3).startswith(stem):
                return date(int(m.group(1)), month, int(m.group(2)))
    m = re.search(r"(\d{4})-yil (\d{1,2})-([a-zʻ’']+)", note)
    if m:
        for stem, month in lexuz.UZL_MONTHS.items():
            if m.group(3).lower().replace("ʻ", "").startswith(stem):
                return date(int(m.group(1)), month, int(m.group(2)))
    return None


def _upsert_entry(conn: Connection, values: dict[str, Any]) -> UUID:
    stmt = insert(reg.entries).values(id=uuid7(), **values)
    keys = ("registry_id", "document_version_id", "position")
    stmt = stmt.on_conflict_do_update(
        index_elements=list(keys), set_={k: stmt.excluded[k] for k in values if k not in keys}
    )
    conn.execute(stmt)
    return conn.execute(
        select(reg.entries.c.id).where(and_(*(reg.entries.c[k] == values[k] for k in keys)))
    ).scalar_one()


def _exchange_entries(conn: Connection, spec: RegistrySpec, pages: list[LoadedPage]) -> list[UUID]:
    official = _newest(pages, spec.document, "uz-Cyrl")
    if official is None:
        raise UnprocessableData(f"{spec.document}: rasmiy matn saqlanmagan.", code="regulatory_text_missing")
    annex = lexuz.parse_exchange_annex(official.lines)
    latin = _newest(pages, spec.document, "uz-Latn")
    russian = _newest(pages, spec.document, "ru")
    names_uz = (
        {i.position: i.name for i in lexuz.parse_exchange_annex(latin.lines).items}
        if latin and _same_edition(official, latin)
        else {}
    )
    names_ru = (
        {i.position: i.name for i in lexuz.parse_exchange_annex(russian.lines).items}
        if russian and _same_edition(official, russian)
        else {}
    )
    general = [annex.general_note] if annex.general_note else []
    effective_from = _wording_date(annex.wording_note)
    ids: list[UUID] = []
    for item in annex.items:
        notes = list(general)
        if item.marks:
            notes.append(f"{item.marks} {annex.footnotes.get(item.marks, '')}".strip())
        ids.append(
            _upsert_entry(
                conn,
                {
                    "registry_id": spec.id,
                    "document_version_id": official.version_id,
                    "position": str(item.position),
                    "official_name": item.name,
                    "name_uz": names_uz.get(item.position),
                    "name_uzc": item.name,
                    "name_ru": names_ru.get(item.position),
                    "classification_code": None,
                    "applicability": spec.applicability,
                    "units": [],
                    "footnotes": notes,
                    "status": "verified_from_source",
                    "effective_from": effective_from,
                    "effective_to": None,
                },
            )
        )
    # Expired positions: the current text keeps only the amendment note, so the name is read from the newest stored
    # earlier official edition that still lists the position.
    earlier = sorted(
        (
            p
            for p in pages
            if p.page.document == spec.document and p.page.language == "uz-Cyrl" and p.page.edition_query
        ),
        key=lambda p: p.page.edition_date or "",
        reverse=True,
    )
    for gone in annex.expired:
        source: LoadedPage | None = None
        named: lexuz.AnnexItem | None = None
        for candidate in earlier:
            found = [
                i for i in lexuz.parse_exchange_annex(candidate.lines).items if i.position == gone.position
            ]
            if found:
                source, named = candidate, found[0]
                break
        if source is None or named is None:
            raise UnprocessableData(
                f"{spec.document}: {gone.position}-pozitsiya nomi saqlangan tahrirlarda topilmadi.",
                code="regulatory_text_missing",
            )
        old = lexuz.parse_exchange_annex(source.lines)
        ids.append(
            _upsert_entry(
                conn,
                {
                    "registry_id": spec.id,
                    "document_version_id": source.version_id,
                    "position": str(gone.position),
                    "official_name": named.name,
                    "name_uz": None,
                    "name_uzc": named.name,
                    "name_ru": None,
                    "classification_code": None,
                    "applicability": spec.applicability,
                    "units": [],
                    "footnotes": [*general, gone.note],
                    "status": "expired",
                    "effective_from": _wording_date(old.wording_note),
                    "effective_to": date.fromordinal(gone.expires_on.toordinal() - 1),
                },
            )
        )
    return ids


def _essential_entries(conn: Connection, spec: RegistrySpec, pages: list[LoadedPage]) -> list[UUID]:
    official = _newest(pages, spec.document, "uz-Cyrl")
    if official is None:
        raise UnprocessableData(f"{spec.document}: rasmiy matn saqlanmagan.", code="regulatory_text_missing")
    goods = lexuz.parse_essential_list(official.lines)
    latin = _newest(pages, spec.document, "uz-Latn")
    latin_goods = (
        lexuz.parse_essential_list(latin.lines) if latin and _same_edition(official, latin) else None
    )
    names_uz = {i.position: i.name for i in latin_goods.items} if latin_goods else {}
    note = latin_goods.note if latin_goods and latin_goods.note else goods.note
    ids = []
    for item in goods.items:
        ids.append(
            _upsert_entry(
                conn,
                {
                    "registry_id": spec.id,
                    "document_version_id": official.version_id,
                    "position": str(item.position),
                    "official_name": item.name,
                    "name_uz": names_uz.get(item.position),
                    "name_uzc": item.name,
                    "name_ru": None,  # lex.uz: the act has no Russian text
                    "classification_code": None,
                    "applicability": spec.applicability,
                    "units": [],
                    "footnotes": [note] if note else [],
                    "status": "verified_from_source",
                    "effective_from": goods.wording_published_on,
                    "effective_to": None,
                },
            )
        )
    return ids


def _requirement(conn: Connection, pages: list[LoadedPage]) -> UUID | None:
    official = _newest(pages, "vmq-716", "uz-Cyrl")
    latin = _newest(pages, "vmq-716", "uz-Latn")
    if official is None:
        return None
    official_def = lexuz.parse_sharp_swing_definition(official.lines)
    latin_def = (
        lexuz.parse_sharp_swing_definition(latin.lines) if latin and _same_edition(official, latin) else None
    )
    shown = latin_def or official_def
    description = (
        f"«{shown.nizom_title}»ning {shown.point}-bandi: «{shown.definition}». "
        "Qonun mahsulot narxi haqida gapiradi va sotuvchi yoki hudud kesimini belgilamaydi; qoidani har bir "
        "korxona–mahsulot qatoriga qo‘llash jamoaning tahliliy qo‘llanmasi (signal metodida shunday yoziladi)."
    )
    params: dict[str, str | int | float] = {
        "window_days": shown.window_days,
        "window_rule": "oxirgi 30 kungacha bo‘lgan davr",
        "comparison": ">=",
        "threshold": "cbu_base_rate",
        "threshold_rate_id": "cbu_base_rate",
        "registry_id": "essential_goods",
        "nizom_point": shown.point,
        "nizom_title": shown.nizom_title,
        "definition_verbatim": shown.definition,
        "definition_official_uzc": official_def.definition,
    }
    if shown.amendment_note:
        params["wording_note"] = shown.amendment_note
    stmt = insert(reg.monitoring_requirements).values(
        id=uuid7(),
        document_version_id=official.version_id,
        code=REQUIREMENT_CODE,
        clause=REQUIREMENT_CLAUSE,
        description_uz=description,
        parameters=params,
        status="verified_from_source",
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["document_version_id", "code"],
        set_={"clause": REQUIREMENT_CLAUSE, "description_uz": description, "parameters": params},
    )
    conn.execute(stmt)
    return official.version_id


def _rates(conn: Connection, store: LocalObjectStore, items: list[RateBytes]) -> int:
    n = 0
    for item in items:
        store.put_bytes(item.data)
        store.put_bytes(item.page_data)
        for period in parse_rate_workbook(item.data):
            stmt = insert(reg.reference_rates).values(
                id=uuid7(),
                rate_id=period.rate_id,
                value=Decimal(str(period.value)),
                effective_from=period.effective_from,
                effective_to=period.effective_to,
                source_url=item.rates.url,
                retrieved_at=datetime.fromisoformat(item.rates.retrieved_at),
                sha256=item.rates.sha256,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["rate_id", "effective_from"],
                set_={
                    "value": stmt.excluded.value,
                    "effective_to": stmt.excluded.effective_to,
                    "source_url": stmt.excluded.source_url,
                    "retrieved_at": stmt.excluded.retrieved_at,
                    "sha256": stmt.excluded.sha256,
                },
            )
            conn.execute(stmt)
            n += 1
    return n


def _apply_mappings(conn: Connection, live: dict[tuple[str, str], UUID]) -> int:
    n = 0
    for m in MAPPINGS:
        entry_id = live.get((m.registry, str(m.position)))
        if entry_id is None or m.product_id not in catalog.BY_ID:
            continue
        confirmed = m.status == "confirmed"
        stmt = insert(reg.entry_products).values(
            id=uuid7(),
            entry_id=entry_id,
            product_id=m.product_id,
            mapping_rule={"catalog": CURATED, "rule": m.rule},
            method="manual",
            confidence=Decimal("1") if confirmed else Decimal("0.5"),
            status=m.status,
            reviewed_at=utcnow() if confirmed else None,
        )
        # A corrected curated mapping (e.g. bread demoted to needs_review: 1-navli un noni is not qolipli non) reaches
        # databases loaded earlier, but only rows the curated catalog wrote itself; an analyst's decision is kept.
        excluded = stmt.excluded
        inserted = conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["entry_id", "product_id"],
                set_={
                    "status": excluded.status,
                    "confidence": excluded.confidence,
                    "mapping_rule": excluded.mapping_rule,
                    "reviewed_at": excluded.reviewed_at,
                },
                where=and_(
                    reg.entry_products.c.reviewed_by.is_(None),
                    reg.entry_products.c.method == "manual",
                    reg.entry_products.c.mapping_rule["catalog"].astext == CURATED,
                    reg.entry_products.c.status != excluded.status,
                ),
            ).returning(reg.entry_products.c.id)
        ).first()
        n += int(inserted is not None)
    # Analyst decisions on an older entry carry over to the new entry with the same position and verbatim name.
    conn.execute(
        text(
            """
            INSERT INTO reg.entry_products (id, entry_id, product_id, mapping_rule, method, confidence, status,
                                            reviewed_by, reviewed_at)
            SELECT gen_random_uuid(), new.id, ep.product_id, ep.mapping_rule, ep.method, ep.confidence, ep.status,
                   ep.reviewed_by, ep.reviewed_at
            FROM reg.entry_products ep
            JOIN reg.entries old ON old.id = ep.entry_id AND old.status = 'superseded'
            JOIN reg.entries new ON new.registry_id = old.registry_id AND new.position = old.position
                                 AND new.official_name = old.official_name AND new.status <> 'superseded'
            ON CONFLICT (entry_id, product_id) DO NOTHING
            """
        )
    )
    return n


def load(
    conn: Connection, store: LocalObjectStore, pages: list[PageBytes], rates: list[RateBytes]
) -> dict[str, Any]:
    """Store pages and rates, parse the registries and the requirement. Safe to run repeatedly."""
    loaded: list[LoadedPage] = []
    new_versions = 0
    titles: dict[str, str] = {}
    for item in pages:
        lines = lexuz.html_to_lines(item.data.decode("utf-8"))
        if item.page.role == "official" and item.page.edition_query is None:
            titles[item.page.document] = lexuz.page_info(lines).title
    for item in pages:
        doc_title = titles.get(item.page.document) or item.page.document
        document_id = _document_id(conn, item.page.document, doc_title)
        version_id, created = _version(conn, store, document_id, item)
        new_versions += int(created)
        loaded.append(LoadedPage(item.page, version_id, lexuz.html_to_lines(item.data.decode("utf-8"))))
    for spec in REGISTRIES:
        registry_document = conn.execute(
            select(reg.documents.c.id).where(reg.documents.c.slug == spec.document)
        ).scalar_one_or_none()
        stmt = insert(reg.registries).values(
            id=spec.id,
            name_uz=spec.name_uz,
            description_uz=spec.description_uz,
            document_id=registry_document,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "name_uz": spec.name_uz,
                    "description_uz": spec.description_uz,
                    "document_id": registry_document,
                },
            )
        )
    live: dict[tuple[str, str], UUID] = {}
    counts: dict[str, int] = {}
    for spec in REGISTRIES:
        ids = (
            _exchange_entries(conn, spec, loaded)
            if spec.id == "exchange_listed"
            else _essential_entries(conn, spec, loaded)
        )
        conn.execute(
            update(reg.entries)
            .where(reg.entries.c.registry_id == spec.id, reg.entries.c.id.not_in(ids))
            .values(status="superseded")
        )
        for row in conn.execute(
            select(reg.entries.c.id, reg.entries.c.position).where(reg.entries.c.id.in_(ids))
        ):
            live[(spec.id, row.position)] = row.id
        counts[spec.id] = len(ids)
    requirement_version = _requirement(conn, loaded)
    rate_rows = _rates(conn, store, rates)
    mappings = _apply_mappings(conn, live)
    return {
        "pages": len(pages),
        "new_versions": new_versions,
        "entries": counts,
        "requirement_version": str(requirement_version) if requirement_version else None,
        "reference_rate_rows": rate_rows,
        "new_mappings": mappings,
    }


# ----------------------------------------------------------------------------------------------------------- read
def _version_status(conn: Connection) -> dict[UUID, str]:
    rows = conn.execute(
        select(
            reg.document_versions.c.id,
            reg.document_versions.c.document_id,
            reg.document_versions.c.edition_date,
            reg.document_versions.c.retrieved_at,
            reg.document_versions.c.notes,
        )
    ).all()
    newest: dict[tuple[UUID, str], tuple[Any, Any, UUID]] = {}
    for r in rows:
        notes = json.loads(r.notes) if r.notes else {}
        if notes.get("edition_query"):
            continue
        key = (r.document_id, notes.get("language", ""))
        rank = (r.edition_date or date.min, r.retrieved_at, r.id)
        if key not in newest or rank > newest[key]:
            newest[key] = rank
    current = {v[2] for v in newest.values()}
    return {r.id: ("current" if r.id in current else "superseded") for r in rows}


def document_title(
    official: str, latin_page_title: str | None
) -> tuple[str, Literal["source", "transliteration"]]:
    """The Uzbek Latin title of an act: lex.uz's own Latin page when one is stored, else the official title
    transliterated."""
    if latin_page_title and latin_page_title.strip():
        return typeset_apostrophes(latin_page_title).strip(), "source"
    return transliterate(typeset_apostrophes(official)).strip(), "transliteration"


@lru_cache(maxsize=64)
def _page_title(objects_dir: str, storage_key: str) -> str | None:
    """The act's title on one stored page; content-addressed, so a key always gives the same title."""
    try:
        with LocalObjectStore(Path(objects_dir)).open(storage_key) as fh:
            lines = lexuz.html_to_lines(fh.read().decode("utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    return lexuz.page_info(lines).title or None


def list_documents(conn: Connection, store_dir: Path | None = None) -> list[DocumentOut]:
    status = _version_status(conn)
    objects_dir = str(store_dir or get_settings().objects_dir)
    out = []
    for d in conn.execute(select(reg.documents).order_by(reg.documents.c.slug)).mappings():
        versions = list(
            conn.execute(
                select(reg.document_versions)
                .where(reg.document_versions.c.document_id == d["id"])
                .order_by(
                    reg.document_versions.c.edition_date.desc(), reg.document_versions.c.retrieved_at.desc()
                )
            ).mappings()
        )
        latin = next(
            (
                v
                for v in versions
                if status.get(v["id"]) == "current"
                and json.loads(v["notes"] or "{}").get("language") == "uz-Latn"
            ),
            None,
        )
        title, basis = document_title(
            d["title"], _page_title(objects_dir, latin["storage_key"]) if latin else None
        )
        out.append(
            DocumentOut(
                slug=d["slug"],
                title=title,
                source_title=d["title"],
                title_basis=basis,
                doc_type=d["doc_type"],
                number=d["number"],
                adopted_on=d["adopted_on"],
                issuer=d["issuer"],
                url=d["url"],
                versions=[
                    DocumentVersionOut(
                        id=str(v["id"]),
                        edition_date=v["edition_date"],
                        retrieved_at=v["retrieved_at"],
                        url=v["url"],
                        sha256=v["sha256"],
                        status=status.get(v["id"], "superseded"),  # type: ignore[arg-type]
                        amendments=v["amendments"],
                    )
                    for v in versions
                ],
            )
        )
    return out


def _in_force(as_of: date) -> Any:
    e = reg.entries.c
    return and_(
        e.status != "superseded",
        (e.effective_from.is_(None)) | (e.effective_from <= as_of),
        (e.effective_to.is_(None)) | (e.effective_to >= as_of),
    )


def list_registries(conn: Connection, as_of: date | None = None) -> list[RegistryOut]:
    as_of = as_of or tashkent_today()
    out = []
    for r in conn.execute(
        select(reg.registries, reg.documents.c.slug)
        .join(reg.documents, reg.documents.c.id == reg.registries.c.document_id, isouter=True)
        .order_by(reg.registries.c.id)
    ).mappings():
        count = conn.execute(
            select(text("count(*)"))
            .select_from(reg.entries)
            .where(reg.entries.c.registry_id == r["id"], _in_force(as_of))
        ).scalar_one()
        out.append(
            RegistryOut(
                id=r["id"],
                name_uz=r["name_uz"],
                description_uz=r["description_uz"],
                document_slug=r["slug"] or "",
                entries_in_force=int(count),
            )
        )
    return out


def _widen(a: EntryCoverage, b: EntryCoverage) -> EntryCoverage:
    starts = [d for d in (a.period_start, b.period_start) if d is not None]
    ends = [d for d in (a.period_end, b.period_end) if d is not None]
    return a.model_copy(
        update={"period_start": min(starts) if starts else None, "period_end": max(ends) if ends else None}
    )


EXCHANGE_ORDER = ("observed", "listed_no_prices", "no_public_exchange_data")


def _exchange_check(products: list[str], exchange: dict[str, ExchangeCheck]) -> ExchangeCheck | None:
    """One check for an entry over its mapped products: observed if any product is, else listed if any is listed. A
    "no public exchange data" reading needs every mapped product checked; otherwise there is no check (None)."""
    checks = {p: exchange[p] for p in products if p in exchange}
    if not checks:
        return None
    best = min(checks.values(), key=lambda c: EXCHANGE_ORDER.index(c.status))
    if best.status == "no_public_exchange_data" and len(checks) < len(products):
        return None
    chosen = [(p, c) for p, c in sorted(checks.items()) if c.status == best.status]
    listed = [c.contracts_listed for c in checks.values() if c.contracts_listed is not None]
    names = {p.id: p.uz for p in catalog.PRODUCTS}
    note = (
        chosen[0][1].note_uz
        if len(chosen) == 1
        else " ".join(f"{names.get(p, p)}: {c.note_uz}" for p, c in chosen)
    )
    return ExchangeCheck(
        status=best.status,
        checked_on=max(c.checked_on for _, c in chosen),
        contracts_listed=sum(listed) if len(listed) == len(checks) else None,
        note_uz=note,
    )


def list_entries(
    conn: Connection,
    registry_id: str | None = None,
    as_of: date | None = None,
    coverage: dict[str, list[EntryCoverage]] | None = None,
    exchange: dict[str, ExchangeCheck] | None = None,
) -> list[EntryOut]:
    """Entries in force on `as_of` (default: today in Tashkent). `coverage` maps product_id -> (dataset, class, period)
    of the snapshot; `exchange` maps product_id -> its exchange check (exchange_listed entries only)."""
    as_of = as_of or tashkent_today()
    e = reg.entries
    query = (
        select(e, reg.documents.c.slug, reg.document_versions.c.edition_date)
        .join(reg.document_versions, reg.document_versions.c.id == e.c.document_version_id)
        .join(reg.documents, reg.documents.c.id == reg.document_versions.c.document_id)
        .where(_in_force(as_of))
    )
    if registry_id:
        query = query.where(e.c.registry_id == registry_id)
    rows = conn.execute(query).mappings().all()
    ids = [r["id"] for r in rows]
    products: dict[UUID, list[str]] = {}
    if ids:
        for m in conn.execute(
            select(reg.entry_products.c.entry_id, reg.entry_products.c.product_id)
            .where(reg.entry_products.c.entry_id.in_(ids), reg.entry_products.c.status == "confirmed")
            .order_by(reg.entry_products.c.product_id)
        ):
            products.setdefault(m.entry_id, []).append(m.product_id)
    out = []
    for r in sorted(rows, key=lambda r: (r["registry_id"], int(r["position"]))):
        mapped = products.get(r["id"], [])
        seen: dict[tuple[str, str], EntryCoverage] = {}
        for p in mapped:
            for c in (coverage or {}).get(p, []):
                k = (c.dataset_id, c.data_class)
                prev = seen.get(k)
                seen[k] = c if prev is None else _widen(prev, c)
        covered = [seen[k] for k in sorted(seen)]
        out.append(
            EntryOut(
                id=str(r["id"]),
                registry_id=r["registry_id"],
                position=r["position"],
                official_name=r["official_name"],
                name_uz=r["name_uz"],
                name_uzc=r["name_uzc"],
                name_ru=r["name_ru"],
                classification_code=r["classification_code"],
                applicability=r["applicability"],
                units=list(r["units"] or []),
                footnotes=[str(f) for f in (r["footnotes"] or [])],
                status=r["status"],
                effective_from=r["effective_from"],
                effective_to=r["effective_to"],
                document_slug=r["slug"],
                edition_date=r["edition_date"],
                product_ids=mapped,
                coverage=covered,
                exchange_check=(
                    _exchange_check(mapped, exchange or {}) if r["registry_id"] == "exchange_listed" else None
                ),
            )
        )
    return out


def list_requirements(conn: Connection) -> list[RequirementOut]:
    status = _version_status(conn)
    rows = conn.execute(
        select(reg.monitoring_requirements, reg.documents.c.slug)
        .join(
            reg.document_versions,
            reg.document_versions.c.id == reg.monitoring_requirements.c.document_version_id,
        )
        .join(reg.documents, reg.documents.c.id == reg.document_versions.c.document_id)
        .order_by(reg.monitoring_requirements.c.code)
    ).mappings()
    return [
        RequirementOut(
            code=r["code"],
            clause=r["clause"],
            description_uz=r["description_uz"],
            parameters=r["parameters"],
            status=r["status"],
            document_slug=r["slug"],
        )
        for r in rows
        if status.get(r["document_version_id"]) == "current"
    ]


def list_reference_rates(conn: Connection, rate_id: str | None = None) -> list[dict[str, Any]]:
    q = select(reg.reference_rates).order_by(
        reg.reference_rates.c.rate_id, reg.reference_rates.c.effective_from
    )
    if rate_id:
        q = q.where(reg.reference_rates.c.rate_id == rate_id)
    return [dict(r) for r in conn.execute(q).mappings()]


def map_entry(
    conn: Connection, entry_id: UUID, product_id: str, status: str, actor_id: UUID, rationale: str
) -> dict[str, Any]:
    if product_id not in catalog.BY_ID:
        raise UnprocessableData("Bunday tahliliy mahsulot katalogda yo‘q.", code="unknown_product")
    entry = conn.execute(select(reg.entries).where(reg.entries.c.id == entry_id)).mappings().first()
    if entry is None:
        raise NotFound("Reyestr yozuvi topilmadi.")
    stmt = insert(reg.entry_products).values(
        id=uuid7(),
        entry_id=entry_id,
        product_id=product_id,
        mapping_rule={"catalog": "analyst", "rationale": rationale},
        method="manual",
        confidence=Decimal("1"),
        status=status,
        reviewed_by=actor_id,
        reviewed_at=utcnow(),
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["entry_id", "product_id"],
        set_={
            "status": status,
            "mapping_rule": stmt.excluded.mapping_rule,
            "reviewed_by": actor_id,
            "reviewed_at": stmt.excluded.reviewed_at,
            "confidence": stmt.excluded.confidence,
        },
    )
    conn.execute(stmt)
    row = (
        conn.execute(
            select(reg.entry_products).where(
                reg.entry_products.c.entry_id == entry_id, reg.entry_products.c.product_id == product_id
            )
        )
        .mappings()
        .one()
    )
    return dict(row)


def monitored_products(conn: Connection) -> list[tuple[Any, ...]]:
    """Rows for obs.monitored_products: confirmed mappings of entries that are not superseded."""
    rows = conn.execute(
        select(
            reg.entries.c.registry_id,
            reg.entries.c.id,
            reg.entries.c.position,
            reg.entries.c.official_name,
            reg.entry_products.c.product_id,
            reg.entries.c.status,
            reg.entries.c.document_version_id,
            reg.entries.c.effective_from,
            reg.entries.c.effective_to,
        )
        .join(reg.entry_products, reg.entry_products.c.entry_id == reg.entries.c.id)
        .where(reg.entries.c.status != "superseded", reg.entry_products.c.status == "confirmed")
        .order_by(reg.entries.c.registry_id, reg.entries.c.position, reg.entry_products.c.product_id)
    ).all()
    return [
        (r[0], str(r[1]), r[2], r[3], r[4], r[5], str(r[6]), r[7], r[8])
        for r in sorted(rows, key=lambda r: (r[0], int(r[2]), r[4]))
    ]


def reference_rate_rows(conn: Connection) -> list[tuple[str, Decimal, date, date | None, str, str | None]]:
    return [
        (r.rate_id, r.value, r.effective_from, r.effective_to, r.source_url, r.sha256)
        for r in conn.execute(
            select(reg.reference_rates).order_by(
                reg.reference_rates.c.rate_id, reg.reference_rates.c.effective_from
            )
        )
    ]
