"""File adapters of the international benchmark sources. Ingestion (session data's `ingest._parse`) dispatches every
file kind starting with `intl_` to `parse_for_ingest`, for validation and counts; the snapshot hook parses the same stored
bytes again with the same adapter, so a file is read one way."""

from __future__ import annotations

from xray.modules.intl.adapters import kz_stat
from xray.modules.sources.adapters.common import Parsed, RecordError

FILE_KINDS = (kz_stat.FILE_KIND,)


def parse_for_ingest(kind: str, data: bytes, origin_ref: str | None = None) -> Parsed:
    if kind == kz_stat.FILE_KIND:
        return kz_stat.parse_for_ingest(data)
    out = Parsed(columns=[], encoding="unknown", rows=0)
    out.errors.append(RecordError(None, "no_adapter", f"Bu fayl turi uchun adapter yo‘q: {kind}"))
    return out
