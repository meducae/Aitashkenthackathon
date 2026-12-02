"""Frozen evidence helpers: canonical content hash, JSON normalisation and attachment type sniffing."""

from __future__ import annotations

import io
import math
import zipfile
from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest

from xray.core.errors import UnprocessableData
from xray.modules.investigations import evidence


def test_content_hash_is_canonical_and_cleans_values() -> None:
    a = evidence._clean({"b": 1.5, "a": [math.nan, math.inf, Decimal("2.10")], "d": date(2025, 3, 3)})
    b = {"d": "2025-03-03", "a": [None, None, "2.10"], "b": 1.5}
    assert a == b  # non-finite floats become null, exact decimals stay exact strings, dates are ISO
    assert evidence.content_hash(a) == evidence.content_hash(
        dict(reversed(list(b.items())))
    )  # key order is irrelevant
    assert evidence.content_hash(a) != evidence.content_hash({**b, "b": 1.6})
    with pytest.raises(ValueError):
        evidence.content_hash({"x": math.nan})  # only normalised payloads are hashed
    assert evidence._clean({"u": UUID(int=1)}) == {"u": "00000000-0000-0000-0000-000000000001"}


def test_normalise_round_trips_through_jsonb_and_caps_size(engine, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        out = evidence.normalise(conn, {"x": [1, 2.5, math.nan], "y": {"z": "matn"}})
        assert out == {"x": [1, 2.5, None], "y": {"z": "matn"}}
        assert evidence.content_hash(out) == evidence.content_hash({"y": {"z": "matn"}, "x": [1, 2.5, None]})
        monkeypatch.setattr(evidence, "MAX_PAYLOAD_BYTES", 10)
        with pytest.raises(UnprocessableData) as exc:
            evidence.normalise(conn, {"x": "a" * 100})
        assert exc.value.code == "evidence_too_large"


def _ooxml(part: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr(f"{part}document.xml", "<x/>")
    return buf.getvalue()


@pytest.mark.parametrize(
    ("data", "name", "media"),
    [
        (b"%PDF-1.7\n", "a.bin", "application/pdf"),
        (b"\x89PNG\r\n\x1a\nrest", "a.pdf", "image/png"),
        (b"\xff\xd8\xff\xe0rest", "a", "image/jpeg"),
        (b"narx;sana\n12;2025-03-03\n", "jadval.CSV", "text/csv"),
        ("Matn o‘zbekcha.".encode(), "xat.txt", "text/plain"),
    ],
)
def test_sniff_reads_the_bytes_not_the_name(data: bytes, name: str, media: str) -> None:
    assert evidence.sniff(data, name) == media


def test_sniff_recognises_office_files_and_refuses_the_rest() -> None:
    assert evidence.sniff(_ooxml("word/"), "x.docx").endswith("wordprocessingml.document")
    assert evidence.sniff(_ooxml("xl/"), "x.xlsx").endswith("spreadsheetml.sheet")
    refused = (
        b"MZ\x90\x00\x03",
        b"PK\x03\x04not a zip",
        _ooxml("ppt/"),
        b"\x00\x01binary",
        b"\xff\xfe\xfa",
        b"ok\x1b[2J",
    )
    for data in refused:
        with pytest.raises(UnprocessableData) as exc:
            evidence.sniff(data, "a.pdf")
        assert exc.value.code == "unsupported_attachment"


def test_attachment_needs_content_and_respects_the_cap(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    from xray.core.objectstore import LocalObjectStore

    store = LocalObjectStore(tmp_path)
    with pytest.raises(UnprocessableData) as empty:
        evidence.freeze_attachment(store, b"", "a.txt", "observed_authorized")
    assert empty.value.code == "empty_attachment"
    frozen = evidence.freeze_attachment(store, b"%PDF-1.4\n", 'x/../"y".pdf', "observed_authorized")
    assert frozen.media_type == "application/pdf" and frozen.payload["filename"] == "x..y.pdf"
    assert frozen.content_sha256 == frozen.payload["sha256"] and frozen.snapshot_id is None
    monkeypatch.setattr(evidence, "MAX_ATTACHMENT_BYTES", 4)
    with pytest.raises(UnprocessableData) as big:
        evidence.freeze_attachment(store, b"%PDF-1.4\n", "a.pdf", "observed_authorized")
    assert big.value.code == "attachment_too_large"
