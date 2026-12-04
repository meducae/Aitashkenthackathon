"""A monitoring page uploaded without its URL still leads back to its contract's page (live P1, directive 12 §3).

On the live server the uzex.uz pages were uploaded by hand, so their file records have no origin_ref; the rows then
carried no source_url and «Asl satrlarni ochish» had no link. The file name carries the contract (the collector's own
naming, which ingest already reads), so the rows cite that contract's page; a collected page keeps its stored URL."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest

from xray.core.errors import UnprocessableData
from xray.modules.sources import ingest


def _page(rows: list[tuple[str, str, str]]) -> bytes:
    body = "".join(f"<tr><td>{d}</td><td>{lo}</td><td>{hi}</td></tr>" for d, lo, hi in rows)
    return (
        "<html><body><table><tr><th>Savdoga qo'yish sanasi</th><th>Minimal narx</th><th>Maksimal narx</th></tr>"
        "<tr><td>Davr: 05.11.2026 - 04.12.2026 Shartnoma nomi: Сжиженный газ TRIMARD BIZNES</td></tr>"
        f"{body}</table></body></html>"
    ).encode()


def _row(origin_ref: str | None) -> ingest.FileRow:
    return ingest.FileRow(
        id=uuid4(), source_id="uzex_monitoring", sha256="0" * 64, bytes=1,
        original_name="monitoring_424896_2026-12-03.html", storage_key="x",
        origin="upload" if origin_ref is None else "fetch", origin_ref=origin_ref, file_kind="monitoring_html",
        data_class=None, received_at=datetime.fromisoformat("2026-12-03T05:00:00+00:00"), status="ingested",
        columns=None, row_count=2,
    )  # fmt: skip


PAGE = _page(
    [
        ("2026.11.17", "11550000.00 сум", "15550999.00 сум"),
        ("2026.11.16", "11499999.00 сум", "11525000.00 сум"),
    ]
)


def test_an_uploaded_page_without_its_url_cites_its_contract_page() -> None:
    parsed = ingest.parse_stored(_row(None), PAGE)
    assert parsed.prices and {p.source_url for p in parsed.prices} == {
        "https://uzex.uz/home/monitoring?contractid=424896"
    }


def test_a_collected_page_keeps_the_url_it_was_fetched_from() -> None:
    fetched = "https://uzex.uz/home/monitoring?contractid=424896&start=2026-11-05&end=2026-12-04"
    parsed = ingest.parse_stored(_row(fetched), PAGE)
    assert {p.source_url for p in parsed.prices} == {fetched}


def test_a_name_without_a_contract_gives_no_page_and_no_rows() -> None:
    """Nothing is invented: without an origin_ref and without a contract in the name there is no page to cite, and
    the file is refused as before (contract_id_missing), so no row carries a made-up URL."""
    row = _row(None)
    row = row.__class__(**{**row.__dict__, "original_name": "monitoring_page.html"})
    with pytest.raises(UnprocessableData) as refused:
        ingest.parse_stored(row, PAGE)
    assert refused.value.code == "contract_id_missing"
