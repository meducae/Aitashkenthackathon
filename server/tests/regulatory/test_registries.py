"""Registries A and B, the sharp-swing requirement and the CBU base rate, all from the stored copies in
data/reference/regulatory (no network). Expected values are the verified facts in docs/data/SOURCES_STAGE_A.md."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update

from xray.core.objectstore import LocalObjectStore
from xray.db.schema import reg
from xray.modules.regulatory import lexuz, service
from xray.modules.regulatory.reference import parse_rate_workbook, read_reference
from xray.settings import get_settings

REF_DIR = get_settings().reference_dir / "regulatory"


@pytest.fixture(scope="module")
def reference():  # type: ignore[no-untyped-def]
    return read_reference(REF_DIR)


def _lines(reference, key: str) -> list[str]:  # type: ignore[no-untyped-def]
    page = next(p for p in reference.pages if p.key == key)
    return lexuz.html_to_lines(reference.read(page.path, page.sha256).decode("utf-8"))


def test_manifest_hashes_match_the_committed_files(reference) -> None:  # type: ignore[no-untyped-def]
    for page in reference.pages:
        reference.read(page.path, page.sha256)  # raises on a mismatch
        assert page.url.startswith("https://lex.uz/")
        assert page.retrieved_at and page.content_sha256
    for rates in reference.rates:
        reference.read(rates.path, rates.sha256)
        assert rates.url.startswith("https://cbu.uz/")


def test_registry_a_is_parsed_from_the_text(reference) -> None:  # type: ignore[no-untyped-def]
    lines = _lines(reference, "pq-3386_uz-Cyrl")
    info = lexuz.page_info(lines)
    annex = lexuz.parse_exchange_annex(lines)
    assert info.newest_edition == date(2024, 12, 28)
    assert annex.positions == list(range(1, 39))
    assert len(annex.items) == 37
    assert [(e.position, e.expires_on) for e in annex.expired] == [(13, date(2025, 1, 1))]
    marked = {i.position: i.marks for i in annex.items if i.marks}
    assert marked == {23: "*", 24: "*", 25: "*", 26: "*", 27: "*", 38: "**"}
    assert set(annex.footnotes) == {"*", "**"}
    names = {i.position: i.name for i in annex.items}
    assert names[17] == "Шакар" and names[15] == "Цемент" and names[1] == "Автомобиль бензини"
    old = lexuz.parse_exchange_annex(_lines(reference, "pq-3386_uz-Cyrl_2024-09-11"))
    assert {i.position: i.name for i in old.items}[13] == "Қора металлар прокати"
    # Latin and Russian pages of the same edition number the same positions.
    for key in ("pq-3386_uz-Latn", "pq-3386_ru"):
        other = lexuz.parse_exchange_annex(_lines(reference, key))
        assert [i.position for i in other.items] == [i.position for i in annex.items]


def test_registry_b_and_the_sharp_swing_definition(reference) -> None:  # type: ignore[no-untyped-def]
    lines = _lines(reference, "vmq-716_uz-Latn")
    goods = lexuz.parse_essential_list(lines)
    assert [i.name for i in goods.items] == [
        "Bugʻdoy va un",
        "Qolipli non",
        "Mol goʻshti",
        "Parranda goʻshti",
        "Tuxum",
        "Paxta yogʻi",
        "Kungaboqar yogʻi",
        "Guruch",
        "Shakar",
        "Sut (qadoqlangan)",
    ]
    assert goods.wording_published_on == date(2024, 3, 29)
    official = _lines(reference, "vmq-716_uz-Cyrl")
    info = lexuz.page_info(official)
    # The edition list shows 16.12.2025 (resolution No. 791) as the newest edition; the list keeps the No. 165 wording.
    assert info.editions == [date(2025, 12, 16), date(2024, 3, 29), date(2022, 12, 21)]
    assert [p.registry_ref for p in info.publications] == [
        "09/22/716/1106",
        "09/24/165/0251",
        "09/25/791/1167",
    ]
    definition = lexuz.parse_sharp_swing_definition(lines)
    assert definition.point == 3
    assert definition.window_days == 30
    assert "Markaziy bankning asosiy stavkasiga teng yoki undan yuqori" in definition.definition
    assert definition.nizom_title.startswith(
        "Ijtimoiy ahamiyatga ega mahsulotlar narxlarining keskin tebranishi"
    )
    assert definition.nizom_title.endswith("nizom")


def test_cbu_rate_workbook_splits_base_and_refinancing_rate(reference) -> None:  # type: ignore[no-untyped-def]
    item = reference.rates[0]
    periods = parse_rate_workbook(reference.read(item.path, item.sha256))
    base = [p for p in periods if p.rate_id == "cbu_base_rate"]
    assert base[0].effective_from == date(2020, 1, 1) and base[0].value == 16
    latest = base[-1]
    assert latest.effective_from == date(2025, 3, 24) and latest.effective_to is None and latest.value == 14
    in_2024 = [p for p in base if p.effective_from <= date(2024, 9, 1) <= (p.effective_to or date.max)]
    assert [p.value for p in in_2024] == [13.5]
    assert all(
        p.effective_to and p.effective_to < date(2020, 1, 1) for p in periods if p.rate_id != "cbu_base_rate"
    )


def test_load_is_idempotent_and_counts_come_from_text(engine, reference) -> None:  # type: ignore[no-untyped-def]
    store = LocalObjectStore(get_settings().objects_dir)
    pages, rates = service.pages_from_reference(reference)
    with engine.begin() as conn:
        first = service.load(conn, store, pages, rates)
    with engine.begin() as conn:
        second = service.load(conn, store, pages, rates)
        versions = conn.execute(select(func.count()).select_from(reg.document_versions)).scalar_one()
        entries = conn.execute(select(func.count()).select_from(reg.entries)).scalar_one()
    assert second["new_versions"] == 0 and second["new_mappings"] == 0
    assert versions == len(reference.pages)
    assert entries == 48 and first["entries"] == {"exchange_listed": 38, "essential_goods": 10}
    with engine.begin() as conn:
        registries = {r.id: r.entries_in_force for r in service.list_registries(conn, date(2026, 12, 2))}
        before_expiry = {r.id: r.entries_in_force for r in service.list_registries(conn, date(2024, 12, 1))}
        entries_a = service.list_entries(conn, "exchange_listed", date(2024, 12, 1))
        requirements = service.list_requirements(conn)
        rate = service.list_reference_rates(conn, "cbu_base_rate")
        monitored = service.monitored_products(conn)
    assert registries == {"exchange_listed": 37, "essential_goods": 10}
    assert before_expiry["exchange_listed"] == 38
    item13 = next(e for e in entries_a if e.position == "13")
    assert item13.status == "expired" and item13.effective_to == date(2024, 12, 31)
    assert item13.official_name == "Қора металлар прокати" and item13.edition_date == date(2024, 9, 11)
    sugar = next(e for e in entries_a if e.position == "17")
    assert sugar.name_uz == "Shakar" and sugar.name_ru == "Сахар" and sugar.product_ids == ["sugar"]
    assert any("НКМК" in f for f in next(e for e in entries_a if e.position == "38").footnotes)
    [req] = requirements
    assert req.code == "sharp_price_swing_30d"
    assert req.clause == "716-son qaror bilan tasdiqlangan Nizomning 3-bandi"
    assert req.parameters["window_days"] == 30 and req.parameters["threshold"] == "cbu_base_rate"
    assert req.document_slug == "vmq-716"
    assert rate[-1]["value"] == Decimal("14.0000")
    assert ("essential_goods", "9", "sugar") in {(m[0], m[2], m[4]) for m in monitored}
    # needs_review mappings are not projected
    assert not any(m[4] in ("urea", "rebar") for m in monitored)
    # VMQ-716 position 2 is qolipli non and 10 is packaged milk: bread from first-grade flour and fresh milk are
    # labelled needs_review, never monitored as those goods
    assert not any(m[4] in ("bread", "milk_fresh") for m in monitored)
    assert ("essential_goods", "10", "milk_packaged") in {(m[0], m[2], m[4]) for m in monitored}


def test_a_corrected_curated_mapping_reaches_an_older_database(engine, reference) -> None:  # type: ignore[no-untyped-def]
    """A database loaded when bread was mapped to position 2 as confirmed gets the correction on the next load; a
    decision an analyst made (reviewed_by set) is never overwritten by the curated catalogue."""
    store = LocalObjectStore(get_settings().objects_dir)
    pages, rates = service.pages_from_reference(reference)
    bread = (
        select(reg.entry_products.c.id)
        .join(reg.entries, reg.entries.c.id == reg.entry_products.c.entry_id)
        .where(
            reg.entries.c.registry_id == "essential_goods",
            reg.entries.c.position == "2",
            reg.entries.c.status != "superseded",
            reg.entry_products.c.product_id == "bread",
        )
    )

    def status() -> str:
        with engine.connect() as conn:
            row_id = conn.execute(bread).scalar_one()
            return str(
                conn.execute(
                    select(reg.entry_products.c.status).where(reg.entry_products.c.id == row_id)
                ).scalar()
            )

    with engine.begin() as conn:
        service.load(conn, store, pages, rates)
        row_id = conn.execute(bread).scalar_one()
        conn.execute(
            update(reg.entry_products).where(reg.entry_products.c.id == row_id).values(status="confirmed")
        )
    with engine.begin() as conn:
        assert service.load(conn, store, pages, rates)["new_mappings"] == 1
    assert status() == "needs_review"
    with engine.begin() as conn:
        conn.execute(
            update(reg.entry_products)
            .where(reg.entry_products.c.id == row_id)
            .values(status="confirmed", reviewed_by=uuid4())
        )
        service.load(conn, store, pages, rates)
    assert status() == "confirmed"  # the analyst's decision stands
    with engine.begin() as conn:  # leave the module's database as the catalogue wrote it
        conn.execute(
            update(reg.entry_products)
            .where(reg.entry_products.c.id == row_id)
            .values(status="needs_review", reviewed_by=None)
        )


def test_regulatory_api(client, users, engine, reference) -> None:  # type: ignore[no-untyped-def]
    store = LocalObjectStore(get_settings().objects_dir)
    pages, rates = service.pages_from_reference(reference)
    with engine.begin() as conn:
        service.load(conn, store, pages, rates)
    users.login(client, ["analyst"])
    registries = client.get("/api/v1/regulatory/registries").json()
    assert {r["id"]: r["entries_in_force"] for r in registries} == {
        "essential_goods": 10,
        "exchange_listed": 37,
    }
    goods = client.get("/api/v1/regulatory/products", params={"registry_id": "essential_goods"}).json()
    assert len(goods) == 10 and goods[8]["official_name"] == "Шакар"
    docs = client.get("/api/v1/regulatory/documents").json()
    vmq = next(d for d in docs if d["slug"] == "vmq-716")
    current = [v for v in vmq["versions"] if v["status"] == "current"]
    assert {v["edition_date"] for v in current} == {"2025-12-16"}
    pq = next(d for d in docs if d["slug"] == "pq-3386")
    # Latin titles come from lex.uz's own Latin page; the official Cyrillic title stays verbatim beside them
    assert vmq["title"].startswith("Ijtimoiy ahamiyatga ega mahsulotlar narxlari barqarorligini ta’minlash")
    assert vmq["title"].endswith("chora-tadbirlari to‘g‘risida") and vmq["title_basis"] == "source"
    assert vmq["source_title"].startswith("Ижтимоий аҳамиятга эга маҳсулотлар")
    assert pq["title"].startswith("Yoqilg‘i-energetika resurslari") and pq["title_basis"] == "source"
    assert pq["source_title"].startswith("Ёқилғи-энергетика ресурслари")
    assert any(v["status"] == "superseded" and v["edition_date"] == "2024-09-11" for v in pq["versions"])
    reqs = client.get("/api/v1/regulatory/requirements").json()
    assert reqs[0]["parameters"]["window_days"] == 30
    rates_out = client.get("/api/v1/regulatory/reference-rates", params={"rate_id": "cbu_base_rate"}).json()
    assert rates_out[-1]["value"] == "14.0000"
    # analysts cannot map; data operators can, and the mapping is audited
    entry_id = goods[0]["id"]
    denied = client.post(
        f"/api/v1/regulatory/entries/{entry_id}/products", json={"product_id": "bread", "rationale": "x" * 5}
    )
    assert denied.status_code == 403
    users.login(client, ["data_operator"])
    ok = client.post(
        f"/api/v1/regulatory/entries/{entry_id}/products",
        json={"product_id": "bran", "status": "rejected", "rationale": "kepak un emas"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "rejected"
    bad = client.post(
        f"/api/v1/regulatory/entries/{entry_id}/products", json={"product_id": "nope", "rationale": "test"}
    )
    assert bad.status_code == 422
    refresh = client.post("/api/v1/regulatory/documents/pq-3386/refresh")
    assert refresh.status_code == 409 and refresh.json()["code"] == "network_disabled"


def test_document_title_without_a_latin_page_is_transliterated() -> None:
    assert service.document_title("Ижтимоий аҳамиятга эга маҳсулотлар тўғрисида", None) == (
        "Ijtimoiy ahamiyatga ega mahsulotlar to‘g‘risida",
        "transliteration",
    )
    assert service.document_title("x", "Narxlar toʻgʻrisida") == ("Narxlar to‘g‘risida", "source")
