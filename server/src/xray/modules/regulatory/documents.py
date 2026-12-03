"""What the regulatory module stores and where it came from.

Pages are fetched from lex.uz (no robots.txt; one request per second) and cbu.uz (robots.txt allows these paths).
Offline copies with their URL, retrieval time and sha256 are committed under data/reference/regulatory/ (manifest.json),
so a build never needs the network. Registry contents are parsed from the stored pages; nothing below lists goods.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class DocumentSpec:
    slug: str
    doc_type: str
    number: str
    adopted_on: date
    issuer: str
    url: str  # the official-language page
    language: str  # language of the official text


@dataclass(frozen=True)
class PageSpec:
    key: str  # stable key, also the file name under data/reference/regulatory/
    document: str
    url: str
    language: str  # uz-Cyrl | uz-Latn | ru
    role: str  # official | transliteration | translation
    edition_query: str | None = None  # lex.uz ONDATE for a past edition; None = the current edition


DOCUMENTS: tuple[DocumentSpec, ...] = (
    DocumentSpec(
        slug="pq-3386",
        doc_type="presidential_resolution",
        number="PQ-3386",
        adopted_on=date(2017, 11, 14),
        issuer="Oʻzbekiston Respublikasi Prezidenti",
        url="https://lex.uz/uz/docs/3409608",
        language="uz-Cyrl",
    ),
    DocumentSpec(
        slug="vmq-716",
        doc_type="cabinet_resolution",
        number="716",
        adopted_on=date(2022, 12, 19),
        issuer="Oʻzbekiston Respublikasi Vazirlar Mahkamasi",
        url="https://lex.uz/uz/docs/6321693",
        language="uz-Cyrl",
    ),
)
DOCUMENTS_BY_SLUG = {d.slug: d for d in DOCUMENTS}

PAGES: tuple[PageSpec, ...] = (
    PageSpec("pq-3386_uz-Cyrl", "pq-3386", "https://lex.uz/uz/docs/3409608", "uz-Cyrl", "official"),
    PageSpec("pq-3386_uz-Latn", "pq-3386", "https://lex.uz/uz/docs/-3409608", "uz-Latn", "transliteration"),
    PageSpec("pq-3386_ru", "pq-3386", "https://lex.uz/ru/docs/3409606", "ru", "translation"),
    # The edition before PF-229: the only stored text that still names annex position 13 (expired 01.01.2025).
    PageSpec(
        "pq-3386_uz-Cyrl_2024-09-11",
        "pq-3386",
        "https://lex.uz/uz/docs/3409608?ONDATE=11.09.2024%2000",
        "uz-Cyrl",
        "official",
        edition_query="11.09.2024",
    ),
    PageSpec("vmq-716_uz-Cyrl", "vmq-716", "https://lex.uz/uz/docs/6321693", "uz-Cyrl", "official"),
    # lex.uz/uz/mact/-6321693 = docs/-6321693; lex.uz states the act has no Russian text (docs/6321867).
    PageSpec("vmq-716_uz-Latn", "vmq-716", "https://lex.uz/uz/mact/-6321693", "uz-Latn", "transliteration"),
)
PAGES_BY_KEY = {p.key: p for p in PAGES}

CBU_RATE_PAGE = "https://cbu.uz/uz/monetary-policy/refinancing-rate/"
CBU_RATE_LINK_TEXT = "stavka dinamikasi"  # the page links its official history workbook under this caption
# CBU's note on the same page: the base rate exists from 01.01.2020; before that the refinancing rate was the key rate,
# and the history workbook lists both under one title. Rows are split at this date (see reference_rates loader).
CBU_BASE_RATE_FROM = date(2020, 1, 1)


@dataclass(frozen=True)
class RegistrySpec:
    id: str
    document: str
    name_uz: str
    description_uz: str
    applicability: str


REGISTRIES: tuple[RegistrySpec, ...] = (
    RegistrySpec(
        id="exchange_listed",
        document="pq-3386",
        name_uz="Birja orqali sotiladigan mahsulotlar (PQ-3386 ilovasi)",
        description_uz=(
            "Monopolist korxonalar va davlat ulushi 50 foiz va undan ortiq bo‘lgan yuridik shaxslar ichki bozorda faqat "
            "birja savdolari orqali sotadigan yuqori likvidli va monopol turdagi mahsulotlar ro‘yxati. Pozitsiyalar "
            "lex.uz dagi joriy tahrir matnidan o‘qiladi."
        ),
        applicability="wholesale",
    ),
    RegistrySpec(
        id="essential_goods",
        document="vmq-716",
        name_uz="Ijtimoiy ahamiyatga ega mahsulotlar (VMQ-716 Nizomiga 1-ilova)",
        description_uz=(
            "Vazirlar Mahkamasining 716-son qarori bilan tasdiqlangan Nizomga 1-ilovadagi ijtimoiy ahamiyatga ega "
            "mahsulotlar ro‘yxati (sanoat usulida ishlab chiqariladigan va import qilinadigan mahsulotlar)."
        ),
        applicability="both",
    ),
)
REGISTRIES_BY_ID = {r.id: r for r in REGISTRIES}


@dataclass(frozen=True)
class Mapping:
    registry: str
    position: int
    product_id: str
    status: str  # confirmed (exact commodity) | needs_review (family or partial match)
    rule: str


# Team-curated v1 (2026-12-02). Only commodities that exist in the analytical catalogue are mapped. `confirmed`: the
# registry name and the product are the same commodity. `needs_review`: a family or partial match that an analyst must
# confirm (POST /regulatory/entries/{id}/products); it is not projected into obs.monitored_products until then.
MAPPINGS: tuple[Mapping, ...] = (
    Mapping("exchange_listed", 1, "gasoline", "confirmed", "Автомобиль бензини = бензин (TN VED 271012)"),
    Mapping("exchange_listed", 3, "diesel", "confirmed", "Дизель ёқилғиси = дизельное топливо"),
    Mapping("exchange_listed", 4, "polypropylene", "confirmed", "Полипропилен"),
    Mapping("exchange_listed", 5, "polyethylene", "confirmed", "Полиэтилен"),
    Mapping("exchange_listed", 6, "pvc", "confirmed", "Поливинилхлорид (ПВХ)"),
    Mapping("exchange_listed", 9, "urea", "needs_review", "Минерал ўғитлар ⊃ карбамид (oila mosligi)"),
    Mapping("exchange_listed", 9, "ammonium_nitrate", "needs_review", "Минерал ўғитлар ⊃ аммиак селитраси"),
    Mapping("exchange_listed", 10, "copper_cathode", "confirmed", "Катодли мис = катод медный"),
    Mapping("exchange_listed", 13, "steel_sheet", "needs_review", "Қора металлар прокати ⊃ пўлат лист"),
    Mapping("exchange_listed", 13, "rebar", "needs_review", "Қора металлар прокати ⊃ арматура"),
    Mapping("exchange_listed", 15, "cement", "confirmed", "Цемент = портландцемент (TN VED 252329)"),
    Mapping("exchange_listed", 17, "sugar", "confirmed", "Шакар = сахар"),
    Mapping("exchange_listed", 19, "wheat", "confirmed", "Буғдой = пшеница"),
    Mapping("exchange_listed", 20, "barley", "confirmed", "Арпа (Ячмень)"),
    Mapping("exchange_listed", 23, "cottonseed_oil", "confirmed", "Ўсимлик ёғи (пахта) = масло хлопковое"),
    Mapping("exchange_listed", 26, "cotton_meal", "confirmed", "Пахта чигити шроти = шрот хлопковый"),
    Mapping("exchange_listed", 30, "flour", "confirmed", "Буғдой уни = мука пшеничная (TN VED 110100)"),
    Mapping("exchange_listed", 31, "feed", "confirmed", "Омухта ем = комбикорм"),
    Mapping("exchange_listed", 32, "mazut", "confirmed", "Ёқилғи мазути = мазут топочный"),
    Mapping("exchange_listed", 33, "lpg", "confirmed", "Суюлтирилган газ = сжиженный газ"),
    Mapping("exchange_listed", 36, "bitumen", "confirmed", "Нефть битуми = битум нефтяной (TN VED 271320)"),
    Mapping("essential_goods", 1, "wheat", "confirmed", "Bugʻdoy va un: bugʻdoy"),
    Mapping("essential_goods", 1, "flour", "confirmed", "Bugʻdoy va un: un"),
    Mapping(
        "essential_goods",
        2,
        "bread",
        "needs_review",
        "Qolipli non ≠ 1-navli bugʻdoy unidan non: SIAT 013 va narx.stat.uz 114 qolipli non narxini bermaydi",
    ),  # fmt: skip
    Mapping("essential_goods", 3, "beef", "confirmed", "Mol goʻshti"),
    Mapping("essential_goods", 4, "poultry", "confirmed", "Parranda goʻshti"),
    Mapping("essential_goods", 5, "eggs", "confirmed", "Tuxum"),
    Mapping("essential_goods", 6, "cottonseed_oil", "confirmed", "Paxta yogʻi"),
    Mapping("essential_goods", 7, "sunflower_oil", "confirmed", "Kungaboqar yogʻi"),
    Mapping("essential_goods", 8, "rice", "confirmed", "Guruch"),
    Mapping("essential_goods", 9, "sugar", "confirmed", "Shakar"),
    Mapping(
        "essential_goods", 10, "milk_packaged", "confirmed", "Sut (qadoqlangan); yangi sogʻilgan sut emas"
    ),
    Mapping(
        "essential_goods",
        10,
        "milk_fresh",
        "needs_review",
        "Sut (qadoqlangan) ≠ yangi sogʻilgan sut (SIAT 027, narx.stat.uz 127): boshqa mahsulot, tenglashtirilmaydi",
    ),  # fmt: skip
)
