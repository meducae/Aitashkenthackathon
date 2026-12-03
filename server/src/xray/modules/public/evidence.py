"""Evidence for one shown number (GET /public/evidence/{number_id}) and the downloadable evidence pack.

The evidence comes from the snapshot's lineage (_file_id, _line per observation) and the stored file records
(src.source_files: URL, retrieval time, sha256). It lists exactly the rows the number used, so anyone can open the same
pages, find the same rows and recompute the number with the stated formula; `xray verify` does that from the stored raw
files.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, select

from xray.contracts.public import PublicEvidence, PublicEvidenceRow, PublicEvidenceSource
from xray.core.timeutil import utcnow
from xray.db.schema import reg, src
from xray.modules.public.numbers import METHOD_VERSION, Number, Row
from xray.settings import Settings, get_settings

BASE_RATE_FILE = "cbu-base-rate.xlsx"
REG_PREFIX = "reg-"  # the snapshot's file id for the base-rate workbook: reg-<first 16 hex of its sha256>
ZIP_TIME = (2000, 1, 1, 0, 0, 0)  # fixed entry times: the same evidence gives the same bytes


def _source_label(source_id: str) -> str:
    from xray.modules.public.service import _source

    found = _source(source_id)
    return found[0] if found else source_id


def base_rate_reference(conn: Connection, file_id: str) -> dict[str, Any] | None:
    """The reg.reference_rates record behind a `reg-<sha16>` file id: the workbook's full sha256, URL, retrieval."""
    prefix = file_id.removeprefix(REG_PREFIX)
    row = conn.execute(
        select(
            reg.reference_rates.c.sha256, reg.reference_rates.c.source_url, reg.reference_rates.c.retrieved_at
        )
        .where(
            reg.reference_rates.c.rate_id == "cbu_base_rate", reg.reference_rates.c.sha256.startswith(prefix)
        )
        .order_by(reg.reference_rates.c.retrieved_at.desc())
        .limit(1)
    ).first()
    return dict(row._mapping) if row else None


def reference_workbook(settings: Settings | None = None) -> Path:
    return (settings or get_settings()).reference_dir / "regulatory" / BASE_RATE_FILE


def _file_sources(
    conn: Connection, number: Number, settings: Settings | None
) -> dict[str, PublicEvidenceSource]:
    out: dict[str, PublicEvidenceSource] = {}
    label = _source_label(number.source_id)
    for file_id in dict.fromkeys(r.file_id for r in number.rows):
        if file_id.startswith(REG_PREFIX):
            ref = base_rate_reference(conn, file_id)
            path = reference_workbook(settings)
            out[file_id] = PublicEvidenceSource(
                file_sha256=(ref or {}).get("sha256") or "",
                file_name=BASE_RATE_FILE,
                bytes=path.stat().st_size if path.exists() else None,
                url=(ref or {}).get("source_url"),
                retrieved_at=(ref or {}).get("retrieved_at"),
                source_label=label,
            )
            continue
        try:
            uid = UUID(file_id)
        except ValueError:
            continue  # not a stored source file
        f = conn.execute(select(src.source_files).where(src.source_files.c.id == uid)).first()
        if f is None:
            continue
        m = f._mapping
        fetched = m["origin"] == "fetch" and str(m["origin_ref"] or "").startswith("http")
        out[file_id] = PublicEvidenceSource(
            file_sha256=m["sha256"],
            file_name=m["original_name"],
            bytes=m["bytes"],
            url=m["origin_ref"] if fetched else None,
            retrieved_at=m["received_at"],
            source_label=label,
        )
    return out


def _workbook_line(source: PublicEvidenceSource | None, since: Any, settings: Settings | None) -> int | None:
    """The base-rate decision's row in the cbu.uz workbook (the snapshot keeps only the period's index), read from
    the committed copy when its sha256 is the one the snapshot used."""
    import hashlib

    from xray.modules.regulatory.reference import parse_rate_workbook

    path = reference_workbook(settings)
    if source is None or not path.exists():
        return None
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != source.file_sha256:
        return None
    return next(
        (
            p.source_row
            for p in parse_rate_workbook(data)
            if p.rate_id == "cbu_base_rate" and p.effective_from == since
        ),
        None,
    )


def evidence(
    conn: Connection, number: Number, snapshot_id: str, *, stale: bool, settings: Settings | None = None
) -> PublicEvidence:
    sources = _file_sources(conn, number, settings)

    def row(r: Row) -> PublicEvidenceRow:
        s = sources.get(r.file_id)
        line = r.line
        if r.file_id.startswith(REG_PREFIX):
            line = _workbook_line(s, r.obs_date, settings) or 0
        return PublicEvidenceRow(
            role=r.role,  # type: ignore[arg-type]
            observation_id=r.observation_id,
            obs_date=r.obs_date,
            label=r.label,
            value=r.value,
            unit=r.unit,
            file_sha256=s.file_sha256 if s else "",
            url=s.url if s else None,
            line=line,
        )

    return PublicEvidence(
        number_id=number.number_id,
        title_uz=number.title_uz,
        snapshot_id=snapshot_id,
        computed_at=utcnow(),
        data_class=number.data_class,
        value=number.value,
        shown=number.shown,
        precision=number.precision,
        unit=number.unit,
        formula=number.formula,
        method_id=number.method_id,
        method_version=METHOD_VERSION,
        window_start=number.window_start,
        window_end=number.window_end,
        as_of=number.as_of,
        stale=stale,
        sources=list(sources.values()),
        rows=[row(r) for r in number.rows],
        limitations=number.limitations,
        verify_command=f"xray verify {number.number_id}",
    )


# ---------------------------------------------------------------------------------------------------------- pack
README = """Isbot to‘plami: {title}

Ko‘rsatilgan qiymat: {shown}   (aniq qiymat: {value})
Formula: {formula}
Hisob: {snapshot} snapshoti, metod {method} v{version}.

Qanday tekshiriladi:
1. sources.csv dagi sha256 — serverda saqlangan nusxaning xeshi. To‘plamda xom fayllar yo‘q. Manba sahifasini qayta
   yuklash bayt-bayt bir xil nusxa bermaydi (sahifa har javobga o‘z tekshiruv belgisini qo‘shadi), shuning uchun
   saqlangan nusxa bilan solishtirish serverda bajariladi: {verify}
2. rows.csv dagi har bir qatorni manba faylida `line` bo‘yicha toping:
   - CSV: faylning o‘z qatori (sarlavha = 1);
   - HTML jadval: saqlangan sahifadagi sarlavhadan keyingi qator tartibi (birinchi ma’lumot qatori = 1). uzex.uz
     jadvalni sahifalarga bo‘lib beradi va o‘z «№» raqamini sahifalar bo‘ylab davom ettiradi, shuning uchun jonli
     sahifada qatorni `label` ustunidagi nom bo‘yicha toping: u manba yozganidek;
   - XLSX: varaqdagi qator raqami, Excel ko‘rsatganidek;
   - JSON: yozuvning ro‘yxatdagi o‘rni (birinchisi = 1).
3. Formulani shu qiymatlar bilan hisoblang va {precision} kasr xonasigacha yaxlitlang: natija {shown} bo‘lishi kerak.
"""


def _csv(header: list[str], rows: Iterable[list[Any]]) -> bytes:
    out = io.StringIO(newline="")
    w = csv.writer(out, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return out.getvalue().encode("utf-8")


def _iso(value: Any) -> str:
    return value.isoformat() if isinstance(value, datetime) else ("" if value is None else str(value))


def pack(ev: PublicEvidence) -> bytes:
    """rows.csv, sources.csv, method.json and README.txt; deterministic for the same evidence."""
    rows = _csv(
        ["role", "observation_id", "obs_date", "label", "value", "unit", "file_sha256", "url", "line"],
        ([r.role, r.observation_id, r.obs_date.isoformat(), r.label, str(r.value), r.unit, r.file_sha256,
          r.url or "", r.line] for r in ev.rows),
    )  # fmt: skip
    sources = _csv(
        ["file_sha256", "file_name", "bytes", "url", "retrieved_at", "source_label"],
        ([s.file_sha256, s.file_name, "" if s.bytes is None else s.bytes, s.url or "", _iso(s.retrieved_at),
          s.source_label] for s in ev.sources),
    )  # fmt: skip
    method = ev.model_dump(mode="json", exclude={"rows", "sources"})
    readme = README.format(
        title=ev.title_uz, shown=ev.shown, value=ev.value, formula=ev.formula, snapshot=ev.snapshot_id,
        method=ev.method_id, version=ev.method_version, precision=ev.precision, verify=ev.verify_command,
    )  # fmt: skip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in (
            ("README.txt", readme.encode("utf-8")),
            ("method.json", json.dumps(method, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")),
            ("rows.csv", rows),
            ("sources.csv", sources),
        ):
            info = zipfile.ZipInfo(f"{ev.number_id}/{name}", date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return buf.getvalue()
