"""The international benchmark's verified sources: their catalog entries (appended to session data's source registry,
so `xray sources seed` registers them and their committed reference files) and the facts the benchmark shows with
every comparison (attribution, terms, the cities it pairs, the VAT statement).

Only sources whose terms were read and allow this use are here (docs/research/international-benchmark.md). Kyrgyzstan's
National Statistical Committee licenses its site under CC BY-NC-SA 4.0 (non-commercial): it waits for the user's
decision and has no adapter.
"""

from __future__ import annotations

from dataclasses import dataclass

from xray.modules.intl.adapters import kz_stat
from xray.modules.sources.catalog import Dataset, FileKind, SourceSpec

KZ_TERMS_URL = "https://stat.gov.kz/ru/description/"
KZ_PAGE_URL = "https://stat.gov.kz/ru/industries/economy/prices/spreadsheets/?name=19087"
KZ_TERMS_QUOTE = (
    "Пользователи могут использовать официальную статистическую информацию для любых целей … свободно, бесплатно, "
    "бессрочно и без ограничения территории использования, в том числе копировать, публиковать, распространять со "
    "ссылкой на источник, видоизменять и объединять с другой информацией"
)


@dataclass(frozen=True)
class Geography:
    country: str
    geography_id: str
    label: str  # Uzbek Latin
    level: str  # national | city
    role: str  # capital | largest_city | domestic
    reason_uz: str


@dataclass(frozen=True)
class BenchmarkSource:
    source_id: str
    dataset_id: str
    country: str
    label: str
    data_class: str
    price_type: str
    market_type: str
    vat_inclusion: str  # stated_included | stated_excluded | not_stated
    vat_basis: str
    attribution: str
    source_url: str
    terms_url: str
    licence: str
    geographies: tuple[Geography, ...]
    notes: tuple[str, ...] = ()


# The domestic city series the foreign cities are paired with: SIAT 3780, Tashkent city markets (monthly averages).
DOMESTIC_CITY = Geography(
    "UZ",
    "toshkent_shahri",
    "Toshkent shahri",
    "city",
    "domestic",
    "Ichki tomon: SIAT 3780, Toshkent shahri bozorlaridagi oylik o‘rtacha narxlar.",
)

KZ_STAT = BenchmarkSource(
    source_id=kz_stat.SOURCE_ID,
    dataset_id=kz_stat.DATASET_ID,
    country="KZ",
    label="Qozog‘iston, Milliy statistika byurosi: asosiy oziq-ovqat tovarlarining chakana narxlari (oylik)",
    data_class="aggregated_observations",
    price_type="average_market",
    market_type="retail",
    vat_inclusion="not_stated",
    vat_basis=(
        "Jadval va uning metama’lumoti narx QQSni o‘z ichiga olish-olmasligini aytmaydi: iste’molchi to‘lagan chakana "
        "narx sifatida qayd etilgan."
    ),
    attribution="Manba: Qozog‘iston Respublikasi Milliy statistika byurosi (stat.gov.kz), T-15-03-M jadvali",
    source_url=KZ_PAGE_URL,
    terms_url=KZ_TERMS_URL,
    licence="Rasmiy statistika: har qanday maqsadda, manbaga havola bilan (stat.gov.kz/ru/description)",
    geographies=(
        Geography(
            "KZ",
            "kz-astana",
            "Astana",
            "city",
            "capital",
            "Poytaxt: Toshkent shahri (poytaxt) bilan shahar darajasida taqqoslanadi.",
        ),
        Geography(
            "KZ",
            "kz-almaty",
            "Olmaota",
            "city",
            "largest_city",
            "Eng yirik shahar: Toshkent shahri (eng yirik shahar) bilan shahar darajasida taqqoslanadi.",
        ),
    ),  # fmt: skip
    notes=(
        "Respublika o‘rtachasi Toshkent shahri bilan taqqoslanmaydi: hudud darajasi mos emas.",
        "Narxlar tenge, jadval sarlavhasidagi birlikda («в теңге за килограмм»), nomida o‘z birligi bor tovarlar o‘sha "
        "birlikda («литр», «десяток», «350 грамм»).",
    ),
)

SOURCES: tuple[BenchmarkSource, ...] = (KZ_STAT,)
SOURCES_BY_DATASET = {s.dataset_id: s for s in SOURCES}
SOURCES_BY_ID = {s.source_id: s for s in SOURCES}
COUNTRIES_WITH_SOURCES: tuple[str, ...] = tuple(sorted({s.country for s in SOURCES}))

# Catalog entries for session data's source registry (modules/sources/catalog.py appends SOURCE_SPECS).
SOURCE_SPECS: tuple[SourceSpec, ...] = (
    SourceSpec(
        id=kz_stat.SOURCE_ID,
        name="Qozog‘iston: asosiy oziq-ovqat tovarlarining chakana narxlari (stat.gov.kz, oylik)",
        kind="file_bundle",
        provenance="aggregated_observations",
        adapter="intl_kz_stat",
        adapter_version="1",
        description=(
            "Qozog‘iston Milliy statistika byurosi, 15-seriya T-15-03-M: 57 oziq-ovqat tovarining oylik o‘rtacha "
            "chakana narxlari, respublika va 20 shahar bo‘yicha, tengeda. Xalqaro taqqoslash uchun (directive 09 §6.7); "
            "obs.* ga kirmaydi, faqat snapshotning intl sxemasiga."
        ),
        integration_state="manual_upload",
        expected_cadence="P1M",
        homepage_url=KZ_PAGE_URL,
        license="Rasmiy statistika: har qanday maqsadda, manbaga havola bilan (stat.gov.kz/ru/description)",
        file_kinds=(
            FileKind(
                kz_stat.FILE_KIND,
                "xlsx",
                tuple(kz_stat.GEOGRAPHIES),
                name_pattern=r"^kz-stat-t15-03-m-\d{4}-\d{2}\.xlsx$",
                notes="«1» varag‘i: tovar × hudud jadvali; davr sarlavhadan o‘qiladi.",
            ),
        ),
        datasets=(
            Dataset(
                kz_stat.DATASET_ID,
                "Qozog‘iston: oziq-ovqat chakana narxlari (stat.gov.kz, oylik)",
                "average_market_prices",
                "month",
                KZ_STAT.notes,
            ),
        ),
        integration_note="Bir martalik yuklab olish (2026-12-03); takroriy yig‘uvchi foydalanuvchi tasdig‘idan keyin.",
        config={"terms_url": KZ_TERMS_URL, "terms_quote": KZ_TERMS_QUOTE, "terms_checked": "2026-12-03"},
        reference_files=(
            ("intl/kz-stat-t15-03-m-2026-08.xlsx", kz_stat.FILE_KIND),
            ("intl/kz-stat-t15-03-m-2026-09.xlsx", kz_stat.FILE_KIND),
            ("intl/kz-stat-t15-03-m-2026-10.xlsx", kz_stat.FILE_KIND),
        ),
        attribution=KZ_STAT.attribution,
    ),
)
