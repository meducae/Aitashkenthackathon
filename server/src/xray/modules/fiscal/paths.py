"""The two connectors. Each turns its input into canonical receipts and hands them to the same store and integrity
engine, so moving from path (b) to path (a) changes only the connector.

  stage_export()           path (a): parse an uploaded export (fiscal_export v1, CSV or JSONL) in memory and store
                           only its canonical, pseudonymised form
  import_export()          path (a): import a staged export
  submit_receipt_check()   path (b): an analyst's transcription of a receipt they hold, keyed by its QR link
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection

from xray.core.errors import ServiceUnavailable, UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.modules.fiscal import mapping, mxik, parse, store
from xray.modules.fiscal.canon import (
    CanonLine,
    CanonReceipt,
    merchant_pseudonym,
    receipt_from_raw,
    seller_kind_for,
)
from xray.modules.fiscal.link import parse_link
from xray.modules.fiscal.schemas import ReceiptCheckIn
from xray.modules.sources import ingest, regions
from xray.modules.sources.adapters.common import RecordError
from xray.modules.sources.files import sniff
from xray.settings import Settings, get_settings

EXPORT_FORMATS = {"csv": "csv", "json": "jsonl"}
STAGED_KIND = "fiscal_export_v1_staged"  # the canonical, pseudonymised form of an uploaded export
STAGED_FORMAT = "fiscal_export_v1_staged"
SUBMISSION_KIND = "receipt_submission_json"


# ------------------------------------------------------------------------------------------------------ path (a)
def export_kind(data: bytes) -> str:
    """csv or jsonl of fiscal_export v1, by content (never by file name)."""
    detected = sniff(data)
    if detected not in EXPORT_FORMATS:
        raise UnprocessableData(
            f"Fayl formati {detected}: fiscal_export v1 CSV yoki JSONL kutiladi.", code="format_mismatch"
        )
    return EXPORT_FORMATS[detected]


def parse_export(
    data: bytes, *, mapping_version: int = mapping.ACTIVE_VERSION, settings: Settings | None = None
) -> parse.ParsedExport:
    """Parse an export in memory with the same checks as stage_export, storing nothing (a judge's dry run)."""
    settings = settings or get_settings()
    key = pseudonym_key(settings)
    if mapping_version not in mapping.ALIASES:
        raise UnprocessableData(f"Xarita versiyasi yo‘q: {mapping_version}", code="mapping_version_unknown")
    parsed = (
        parse.parse_csv(data, key, mapping_version)
        if export_kind(data) == "csv"
        else parse.parse_jsonl(data, key, mapping_version)
    )
    if parsed.test_fixture and settings.env != "test":
        raise UnprocessableData(
            "Test uchun yozilgan namuna faqat testlarda import qilinadi.", code="test_fixture_refused"
        )
    return parsed


def stage_export(
    conn: Connection,
    file_store: LocalObjectStore,
    data: bytes,
    *,
    original_name: str,
    mapping_version: int = mapping.ACTIVE_VERSION,
    received_by: UUID | None = None,
    settings: Settings | None = None,
) -> tuple[ingest.FileRow, bool]:
    """Parse an uploaded export in memory and store only its canonical, pseudonymised form.

    The delivered bytes are never written to the object store: they carry clear TINs and may carry cashier names,
    phones or cashback data. What is stored (kind fiscal_export_v1_staged) holds the canonical receipts (keyed
    pseudonyms only), the verifications, the line-numbered record errors and the original file's name, sha256, size,
    safe column names and dropped-field counts. It is deterministic, so the same export again is the same stored file.
    A hand-written test fixture is refused outside tests before anything is stored."""
    settings = settings or get_settings()
    key = pseudonym_key(settings)  # refused before the bytes are even read
    if mapping_version not in mapping.ALIASES:
        raise UnprocessableData(f"Xarita versiyasi yo‘q: {mapping_version}", code="mapping_version_unknown")
    fmt = export_kind(data)
    parsed = (
        parse.parse_csv(data, key, mapping_version)
        if fmt == "csv"
        else parse.parse_jsonl(data, key, mapping_version)
    )
    if parsed.test_fixture and settings.env != "test":
        raise UnprocessableData(
            "Test uchun yozilgan namuna faqat testlarda import qilinadi.", code="test_fixture_refused"
        )
    provenance = store.require_source(conn, store.EXPORT_SOURCE)
    document = {
        "format": STAGED_FORMAT,
        "mapping_version": mapping_version,
        "original": {
            "name": original_name,
            "format": parsed.format,
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
            "records": parsed.records,
            "columns": parsed.columns,
            "drift": parsed.drift,
            "duplicate_rows": parsed.duplicate_rows,
            "dropped_never_stored": dict(sorted(parsed.dropped.items())),
            "test_fixture": parsed.test_fixture,
        },
        "errors": [{"line": e.line, "code": e.code, "message": e.message} for e in parsed.errors],
        "receipts": [
            {"record_ref": r.record_ref, "line_refs": [x.source_line for x in r.lines], "receipt": r.raw()}
            for r in parsed.receipts
        ],
        "verifications": [
            {
                "identity": list(v.identity),
                "method": v.method,
                "result": v.result,
                "authority": v.authority,
                "checked_at": v.checked_at.isoformat(),
                "record_ref": v.record_ref,
            }
            for v in parsed.verifications
        ],  # fmt: skip
    }
    staged = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return store.store_file(
        conn, file_store, store.EXPORT_SOURCE, staged, original_name=original_name, file_kind=STAGED_KIND,
        data_class=provenance, origin="upload", received_by=received_by,
    )  # fmt: skip


def _staged(
    document: dict[str, Any],
) -> tuple[list[RecordError], list[CanonReceipt], list[parse.Verification]]:
    errors = [RecordError(e["line"], e["code"], e["message"]) for e in document["errors"]]
    receipts = [receipt_from_raw(r["receipt"], r["record_ref"], r["line_refs"]) for r in document["receipts"]]
    verifications = [
        parse.Verification(
            identity=(v["identity"][0], v["identity"][1], v["identity"][2]),
            method=v["method"],
            result=v["result"],
            authority=v["authority"],
            checked_at=datetime.fromisoformat(v["checked_at"]),
            record_ref=v["record_ref"],
        )
        for v in document["verifications"]
    ]
    return errors, receipts, verifications


def import_export(
    conn: Connection,
    file_store: LocalObjectStore,
    file_id: UUID,
    *,
    mode: str = "incremental",
    triggered_by: UUID | None = None,
    job_id: UUID | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """One ingestion run for one staged export. Record errors keep the delivered file's line numbers; nothing that
    parsed is dropped; a file already imported is a no-op run."""
    settings = settings or get_settings()
    row = ingest.get_file(conn, file_id)
    if row.source_id != store.EXPORT_SOURCE or row.file_kind != STAGED_KIND:
        raise UnprocessableData(
            "Fayl ruxsatli fiskal eksportning qabul qilingan shakli emas.", code="wrong_source"
        )
    run_id = ingest.start_run(
        conn, row.source_id, mode=mode, job_id=job_id, triggered_by=triggered_by,
        checkpoint_before=ingest.get_checkpoint(conn, row.source_id) or None,
    )  # fmt: skip
    if row.status == "ingested":
        skipped = {
            "file": row.original_name,
            "skipped": 1,
            "duplicates": 1,
            "note": "allaqachon import qilingan",
        }
        ingest.finish_run(conn, run_id, status="succeeded", stats=skipped, file_ids=[row.id])
        return {"run_id": str(run_id), "status": "succeeded", "stats": skipped}
    document = json.loads(ingest.read_bytes(row, file_store, settings))
    if document.get("format") != STAGED_FORMAT:
        raise UnprocessableData("Qabul qilingan eksport shakli noma’lum.", code="staged_format_unknown")
    original = document["original"]
    errors, receipts, verifications = _staged(document)
    stats: dict[str, Any] = {
        "file": row.original_name,
        "format": original["format"],
        "original_sha256": original["sha256"],
        "mapping_version": document["mapping_version"],
        "read": original["records"],
        "record_errors": len([e for e in errors if e.line is not None]),
        "errors_by_code": _codes(errors),
        "duplicate_rows": original["duplicate_rows"],
        "dropped_never_stored": original["dropped_never_stored"],
    }
    file_errors = [e for e in errors if e.line is None]
    if original["test_fixture"] and settings.env != "test":
        file_errors.append(
            RecordError(
                None, "test_fixture_refused", "Test uchun yozilgan namuna faqat testlarda import qilinadi."
            )
        )
    store.store_errors(conn, run_id, row.id, errors + [e for e in file_errors if e not in errors])
    if file_errors:
        store.mark_file(conn, row.id, "rejected", original["records"], original["columns"])
        stats.update(accepted=0, rejected=original["records"], error=file_errors[0].message)
        ingest.finish_run(
            conn, run_id, status="failed", stats=stats, file_ids=[row.id], drift=original["drift"],
            error={"message": file_errors[0].message, "code": file_errors[0].code},
        )  # fmt: skip
        return {"run_id": str(run_id), "status": "failed", "stats": stats}
    holder = parse.ParsedExport(format=original["format"], receipts=receipts)
    stats["identical_in_file"] = parse.merge_duplicates(holder)
    resolver = mxik.Resolver.load(conn)
    outcomes: dict[str, int] = {}
    for receipt in holder.receipts:
        out = store.put_receipt(
            conn, receipt, source_id=row.source_id, run_id=run_id, file_id=row.id, resolver=resolver
        )
        outcomes[out.outcome] = outcomes.get(out.outcome, 0) + 1
    verified = 0
    for v in verifications:
        receipt_id = store.receipt_id_by_identity(conn, row.source_id, _identity(*v.identity))
        if receipt_id is None:
            store.store_errors(
                conn, run_id, row.id,
                [RecordError(int(v.record_ref), "verification_receipt_unknown", "tekshiruv yozuvi uchun chek yo‘q")],
            )  # fmt: skip
            continue
        store.put_verification(
            conn, receipt_id, method=v.method, result=v.result, authority=v.authority, checked_at=v.checked_at,
            details={"record_ref": v.record_ref, "file_id": str(row.id)},
        )  # fmt: skip
        verified += 1
    evaluation = store.evaluate_source(conn, row.source_id, run_id)
    stats.update(
        accepted=len(holder.receipts),
        rejected=stats["record_errors"],
        receipts=outcomes,
        verifications=verified,
        test_fixture=original["test_fixture"],
        evaluation=evaluation,
    )
    store.mark_file(conn, row.id, "ingested", original["records"], original["columns"])
    last = store.latest_purchase(conn, row.source_id)
    checkpoint = {"last_purchased_at": last.isoformat() if last else None, "last_file_id": str(row.id)}
    ingest.set_checkpoint(conn, row.source_id, checkpoint, run_id)
    status = "partially_succeeded" if errors or original["drift"] else "succeeded"
    ingest.finish_run(
        conn, run_id, status=status, stats=ingest.jsonable(stats), file_ids=[row.id], drift=original["drift"],
        checkpoint_after=checkpoint,
    )  # fmt: skip
    return {"run_id": str(run_id), "status": status, "stats": ingest.jsonable(stats)}


def _identity(fm: str, number: str, sign: str) -> str:
    from xray.modules.fiscal.canon import identity_key

    return identity_key(fm, number, sign)


def _codes(errors: list[RecordError]) -> dict[str, int]:
    out: dict[str, int] = {}
    for e in errors:
        out[e.code] = out.get(e.code, 0) + 1
    return dict(sorted(out.items()))


# ------------------------------------------------------------------------------------------------------ path (b)
def receipt_from_check(body: ReceiptCheckIn, key: bytes) -> CanonReceipt:
    """The canonical receipt of a submission; identity and (when readable) time come from the link itself."""
    link = parse_link(body.url)
    fiscal_sign = link.fiscal_sign or (body.fiscal_sign or "").strip()
    if not fiscal_sign:
        raise UnprocessableData(
            "Havolada fiskal belgi (s) yo‘q: uni chekdan kiriting.", code="fiscal_sign_required"
        )
    if link.fiscal_sign and body.fiscal_sign and body.fiscal_sign.strip() != link.fiscal_sign:
        raise UnprocessableData(
            "Kiritilgan fiskal belgi havoladagidan farq qiladi.", code="fiscal_sign_mismatch"
        )
    purchased_at: datetime | None = body.purchased_at or link.issued_at
    if purchased_at is None:
        raise UnprocessableData(
            "Chek vaqtini kiriting: havoladagi vaqt o‘qilmadi.", code="purchased_at_required"
        )
    seller_kind, problem = seller_kind_for(body.merchant_tin, body.seller_kind)
    if problem:
        raise UnprocessableData(problem, code="seller_kind")
    if body.region_id is not None and body.region_id not in regions.BY_ID:
        raise UnprocessableData("Hudud noma’lum.", code="region_unknown")
    if not all(line.confirmed for line in body.lines):
        raise UnprocessableData(
            "Har bir satr tahlilchi tomonidan tasdiqlanishi kerak.", code="line_unconfirmed"
        )
    numbers = [line.line_no for line in body.lines]
    if len(numbers) != len(set(numbers)):
        raise UnprocessableData("Satr raqamlari takrorlanmasligi kerak.", code="line_no_duplicate")
    if body.receipt_kind != "sale":
        raise UnprocessableData(
            "Ochiq tekshiruvda faqat sotuv (Xarid) cheklari qabul qilinadi: qaytarish, bo‘nak va kredit narx "
            "kuzatuvi emas.",
            code="receipt_kind_not_sale",
        )
    return CanonReceipt(
        record_ref="1",
        fiscal_module_id=link.terminal_id,
        receipt_number=link.receipt_number,
        fiscal_sign=fiscal_sign,
        receipt_kind=body.receipt_kind,
        purchased_at=purchased_at,
        merchant_pseudonym=merchant_pseudonym(key, body.merchant_tin),
        seller_kind=seller_kind,
        total_amount=body.total_amount,
        discount_amount=body.discount_amount,
        vat_amount=body.vat_amount,
        cash_amount=body.cash_amount,
        card_amount=body.card_amount,
        other_amount=body.other_amount,
        branch_code=(body.branch_code or "").strip() or None,
        region_id=body.region_id,
        district=(body.district or "").strip() or None,
        lines=[
            CanonLine(
                line_no=line.line_no,
                product_name=line.product_name.strip(),
                quantity=line.quantity,
                unit=line.unit.strip(),
                line_amount=line.line_amount,
                discount=line.line_discount,
                classification_code=(line.mxik_code or "").strip() or None,
                gtin=(line.gtin or "").strip() or None,
                vat_rate=line.vat_rate,
                vat_amount=line.line_vat_amount,
                committent_pseudonym=merchant_pseudonym(key, line.committent_tin)
                if line.committent_tin
                else None,
                source_line=1,
            )
            for line in body.lines
        ],
        evidence={
            "link": {
                "url": link.url,
                "kind": link.kind,
                "issued_raw": link.issued_raw,
                "issued_at": link.issued_at.isoformat() if link.issued_at else None,
            },
            "entry_method": body.entry_method,
            "attested": body.attested,
        },
    )


def pseudonym_key(settings: Settings) -> bytes:
    """The key for merchant and committent pseudonyms. Outside the test suite, fiscal writes need XRAY_PSEUDONYM_KEY:
    a TIN (9 digits) or a personal ID (14 digits, structured) hashed under the development key, which is printed in
    the repository, can be recovered by enumeration. The clear values are never stored, so pseudonyms cannot be
    recomputed later: the key is set once, before the first real receipt (docs/data/FISCAL_RECEIPTS.md section 1)."""
    if settings.pseudonym_key is None and settings.env != "test":
        raise ServiceUnavailable(
            "Fiskal ma’lumot yozilmaydi: XRAY_PSEUDONYM_KEY sozlanmagan. Kalitsiz STIR va JSHSHIR kodlanmaydi.",
            code="pseudonym_key_missing",
        )
    return settings.require_pseudonym_key()


def submit_receipt_check(
    conn: Connection,
    file_store: LocalObjectStore,
    body: ReceiptCheckIn,
    *,
    actor_id: UUID,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    key = pseudonym_key(settings)  # refused before anything is read or written
    provenance = store.require_source(conn, store.CHECK_SOURCE)
    receipt = receipt_from_check(body, key)
    link_url = receipt.evidence["link"]["url"]
    created = 0
    for line in body.lines:
        if line.product_id and line.mxik_code:
            created += mxik.map_from_receipt(
                conn, code=line.mxik_code.strip(), product_id=line.product_id, receipt_url=link_url,
                line_no=line.line_no, printed_name=line.product_name, actor_id=actor_id,
            )  # fmt: skip
        elif line.product_id and not line.mxik_code:
            raise UnprocessableData(
                "Tovar moslashtirish uchun satrning MXIK kodi kerak.", code="mxik_required_for_mapping"
            )
    # The stored transcription: canonical content with pseudonyms only (never a TIN), immutable, with its sha256.
    document = {"format": "receipt_check_v1", "receipt": receipt.raw()}
    data = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    row, _ = store.store_file(
        conn, file_store, store.CHECK_SOURCE, data,
        original_name=f"chek_{receipt.fiscal_module_id}_{receipt.receipt_number}.json",
        file_kind=SUBMISSION_KIND, data_class=provenance, origin="upload", origin_ref=link_url, received_by=actor_id,
    )  # fmt: skip
    run_id = ingest.start_run(conn, store.CHECK_SOURCE, mode="incremental", triggered_by=actor_id)
    out = store.put_receipt(
        conn,
        receipt,
        source_id=store.CHECK_SOURCE,
        run_id=run_id,
        file_id=row.id,
        resolver=mxik.Resolver.load(conn),
    )
    if out.outcome == "new":
        store.put_verification(
            # An analyst's attestation, not an authority check: nobody contacted ofd.soliq.uz from the server, so the
            # result stays not_available and the receipt can never become `verified` this way.
            conn, out.receipt_id, method="manual", result="not_available", authority="analyst_attestation",
            details={"link": link_url, "attested": body.attested,
                     "note": "Tahlilchi rasmiy chek sahifasini o‘z brauzerida ochib, satrlarni tasdiqladi."
                     if body.attested else "Tahlilchi rasmiy sahifa bilan solishtirganini tasdiqlamadi."},
        )  # fmt: skip
    evaluation = store.evaluate_source(conn, store.CHECK_SOURCE, run_id)
    store.mark_file(conn, row.id, "ingested", len(body.lines), [])
    stats = {
        "file": row.original_name,
        "read": 1,
        "accepted": 1,
        "rejected": 0,
        "receipts": {out.outcome: 1},
        "lines": len(body.lines),
        "mappings_created": created,
        "evaluation": evaluation,
    }
    ingest.finish_run(conn, run_id, status="succeeded", stats=ingest.jsonable(stats), file_ids=[row.id])
    return {
        "receipt_id": out.receipt_id,
        "outcome": out.outcome,
        "mappings_created": created,
        "run_id": run_id,
    }
