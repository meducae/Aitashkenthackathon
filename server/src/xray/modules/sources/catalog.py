"""The source registry: every source the platform ingests, its data class, file kinds and expected columns.

`xray sources seed` writes these rows to src.sources and the active src.schema_mappings, and registers the committed
reference files. Expected columns are exact; a pattern admits columns a source adds over time (SIAT adds a month
column every month). Anything else is schema drift, reported per file kind.
"""

from __future__ import annotations

from dataclasses import dataclass, field

LABEL_ORGANIZER = "Sintetik baholash — tashkilotchi namunasi"
UZEX_ATTRIBUTION = "Manba: www.uzex.uz"


@dataclass(frozen=True)
class FileKind:
    kind: str
    format: str  # csv | html | xlsx
    expected_columns: tuple[str, ...]
    column_patterns: tuple[str, ...] = ()  # regexes for admitted extra columns
    name_pattern: str | None = None  # regex on the original file name that selects this kind
    notes: str = ""


@dataclass(frozen=True)
class Dataset:
    id: str
    label: str
    observation_kind: str
    freq: str  # day | week | month
    notes: tuple[str, ...] = ()
    demo: bool = False  # generated demo data (decision 53): DemoGenerator datasets only, never a source's


# Demo data (decision 53): where real data is missing, a feature may run on labelled synthetic data. Every demo
# dataset is its own `demo_*` dataset of class synthetic_evaluation, built by a registered generator and marked in
# the snapshot's meta.dataset_demo; it is never presented as real and never mixed with observed data.
DEMO_LABEL = "Namuna ma’lumot"
DEMO_CLASS = "synthetic_evaluation"
DEMO_PREFIX = "demo_"


@dataclass(frozen=True)
class DemoGenerator:
    """A deterministic demo-data generator owned by a module. The builder imports `entry` ("module:function") lazily
    after every real stage and calls it as `generate(con, ctx) -> list[DemoOut]` (xray.warehouse.build.demo).
    `seed` is fixed here, not per snapshot; bump `version` whenever the output changes."""

    id: str  # "<owner area>.<name>", e.g. "fiscal.retail_demo"
    version: str
    seed: str
    entry: str
    owner: str  # the session that owns the generator's module
    description: str  # Uzbek: what it generates and why real data is missing there
    datasets: tuple[Dataset, ...]  # demo=True, ids start with DEMO_PREFIX


# One entry per owner request (the owner writes the generator in its own module).
DEMO_GENERATORS: tuple[DemoGenerator, ...] = (
    DemoGenerator(
        id="fiscal.retail_demo",
        version="1",
        seed="retail-demo-1",
        entry="xray.modules.retail.demo:generate",
        owner="xray-fiscal",
        description="Sintetik chakana tarmoqlari, filiallar va javon narxlari: hech bir chakana manba yig‘ishga ruxsat "
        "bermagan, ruxsatli eksport hali yuklanmagan.",
        datasets=(
            Dataset(
                "demo_retail",
                "Namuna ma’lumot: sintetik chakana tarmoqlar (haqiqiy emas)",  # retail.snapshot.LABELS
                "retail_observations",
                "day",
                demo=True,
            ),
        ),
    ),
    DemoGenerator(
        id="intl.benchmark_demo",
        version="1",
        seed="intl-demo-2026-12",
        entry="xray.warehouse.build.demo:intl_generate",
        owner="intl",
        description="Xalqaro taqqoslash namunasi: tasdiqlangan xorijiy narxlar hali yo‘q.",
        datasets=(
            Dataset(
                "intl_demo",
                "Xalqaro taqqoslash: namuna ma’lumot (generatsiya qilingan, haqiqiy narx emas)",
                "intl_price_observations",
                "month",
                demo=True,
            ),
        ),
    ),
)


@dataclass(frozen=True)
class SourceSpec:
    id: str
    name: str
    kind: str  # file_bundle | http_public | upload_contract | authorized_api
    provenance: str
    adapter: str
    adapter_version: str
    description: str
    integration_state: str
    expected_cadence: str  # ISO 8601 duration or 'static'
    homepage_url: str | None
    license: str | None
    file_kinds: tuple[FileKind, ...]
    datasets: tuple[Dataset, ...]
    integration_note: str | None = None
    config: dict[str, object] = field(default_factory=dict)
    reference_files: tuple[tuple[str, str], ...] = ()  # (path under data/reference, file kind)
    attribution: str | None = None


REGISTRY_DEALS = (
    "Номер сделки", "Дата сделки", "Время сделки", "Тип торгов", "Количество", "Сумма сделки", "Стартовая цена",
    "Номер контракта", "Наименование товара", "Лот", "Единица измерения", "Регион", "Тип контракта",
    "Форма контракта", "Состояние сделки", "ИНН продавца", "ИНН покупателя", "Брокер продавца", "Брокер покупателя",
    "Дата оплаты", "Дата поставки", "Поставлено",
)  # fmt: skip
REGISTRY_CONTRACTS = (
    "Номер контракта", "Наименование продукта", "Марка товара", "Размер товара", "Сорт товара", "Тип товара",
    "Класс товара", "Код ТН ВЭД", "Группа товара", "Категория товара", "Отрасль промышленности",
    "Единица измерения", "Лот", "Валюта", "Базисная цена", "Сумма залога", "Базис поставки", "Регион",
    "Адрес склада", "Тип торгов", "Тип контракта", "Форма контракта", "Срок оплаты", "Срок поставки", "Упаковка",
    "ИНН продавца", "Дата регистрации", "Действует до",
)  # fmt: skip
REGISTRY_PARTICIPANTS = ("ИНН", "Наименование", "Регион", "Вид деятельности", "Роль", "Плательщик НДС")
REGISTRY_BROKERS = ("Код брокера", "Наименование", "ИНН", "Регион")
REGISTRY_RATES = ("Дата", "Курс")
PRICE_CSV_V1 = (
    "date", "entity", "owner", "product", "spec", "unit", "price_type", "price", "quantity", "region", "source_row",
)  # fmt: skip

SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec(
        id="uzex_registry_sample",
        name="Tashkilotchi namunasi: birja bitimlari reyestri (sintetik)",
        kind="file_bundle",
        provenance="synthetic_evaluation",
        adapter="organizer_registry",
        adapter_version="1",
        description=(
            "Hakatona tashkilotchisining 500 000 bitimli namunaviy reyestri. Uning README fayli barcha yozuvlar "
            "o‘ylab topilganini aytadi: faqat sintetik baholash rejimida ko‘rsatiladi, sotuvchilar kod bilan."
        ),
        integration_state="manual_upload",
        integration_note="XRAY_REGISTRY_DIR orqali joyida o‘qiladi; git va obyekt omboriga nusxalanmaydi.",
        expected_cadence="static",
        homepage_url=None,
        license="Hakaton tashkilotchisi; faqat musobaqa doirasida",
        file_kinds=(
            FileKind("deals", "csv", REGISTRY_DEALS, name_pattern=r"^deals_\d{4}\.csv$"),
            FileKind("contracts", "csv", REGISTRY_CONTRACTS, name_pattern=r"^contracts\.csv$"),
            FileKind("participants", "csv", REGISTRY_PARTICIPANTS, name_pattern=r"^participants\.csv$"),
            FileKind("brokers", "csv", REGISTRY_BROKERS, name_pattern=r"^brokers\.csv$"),
            FileKind("usd_rates", "csv", REGISTRY_RATES, name_pattern=r"^usd_rates\.csv$"),
        ),
        datasets=(
            Dataset(
                "uzex_registry_sample",
                LABEL_ORGANIZER,
                "executed_transactions",
                "day",
                (
                    "Barcha yozuvlar o‘ylab topilgan (tashkilotchi README). Bozor yoki chakana narx emas.",
                    "Eksport bitimlari reyestrning o‘z (sintetik) USD kurslari bilan so‘mga o‘girilgan, MB kursi bilan "
                    "emas.",
                    "Har bir mahsulot kaliti bitta auksion turiga tegishli (ingliz, teskari, ikki tomonlama): auksion "
                    "turlari bir qatorga aralashtirilmaydi.",
                    "Teskari auksionda boshlang‘ich narx xaridorning yuqori chegarasi, sotuvchi taklifi emas: bunday "
                    "bitimlar uchun initial_offered qatori yozilmaydi.",
                    "Reyestrda faqat bitimlar bor, sotilmagan takliflar yo‘q: taklif qilingan hajm noma’lum (offered_qty "
                    "bo‘sh); sold_qty bitim hajmi.",
                ),
            ),
        ),
    ),
    SourceSpec(
        id="uzex_monitoring",
        name="uzex.uz: shartnoma bo‘yicha narx darajalari (monitoring)",
        kind="http_public",
        provenance="observed_public",
        adapter="uzex_monitoring",
        adapter_version="1",
        description=(
            "Tovar-xom ashyo birjasining ochiq sahifasi: shartnoma bo‘yicha har bir savdoga qo‘yish sanasidagi "
            "minimal va maksimal narx. Bitim yoki taklif chegarasi ekanligi ko‘rsatilmagan, shuning uchun range_min va "
            "range_max sifatida saqlanadi va o‘rtacha olinmaydi."
        ),
        integration_state="connected",
        integration_note=(
            "Jonli yuklash XRAY_ALLOW_NETWORK_SOURCES=true bilan, sozlangan shartnoma raqamlari uchun, sekundiga ko‘pi "
            "bilan 1 so‘rov (robots.txt /Home/Monitoring ga ruxsat beradi)."
        ),
        expected_cadence="P1D",
        homepage_url="https://uzex.uz/home/monitoring",
        license="Sayt ma’lumotidan foydalanilganda www.uzex.uz ga havola talab qilinadi",
        attribution=UZEX_ATTRIBUTION,
        file_kinds=(
            FileKind(
                "monitoring_csv",
                "csv",
                (
                    "sana",
                    "mahsulot",
                    "nav_qadoq",
                    "sotuvchi",
                    "hudud",
                    "kanal",
                    "narx_turi",
                    "birlik",
                    "narx",
                    "manba",
                ),
                # optional: the contract's lot as the copy states it (2026-12-03)
                column_patterns=(r"^lot$",),
                name_pattern=r"^uzex-.*\.csv$",
                notes="Monitoring sahifasining CSV nusxasi (yuklanadi); ochiq 28 kunlik oyna qoidasi qo‘llanadi.",
            ),
            FileKind(
                "monitoring_html",
                "html",
                ("Savdoga qo'yish sanasi", "Minimal narx", "Maksimal narx"),
                name_pattern=r"^monitoring_\d+_.*\.html$",
            ),
        ),
        datasets=(
            Dataset(
                "uzex_monitoring",
                "uzex.uz narx darajalari (shartnoma bo‘yicha min/maks)",
                "exchange_price_range",
                "day",
                ("Kunlik minimal va maksimal narx; bitim darajasidagi ma’lumot emas.", UZEX_ATTRIBUTION),
            ),
        ),
        config={
            "contract_ids": ["17065", "2374"],
            # Contract ids published in the deal register whose grade maps to an in-force entry of this registry.
            "discover_registry": "exchange_listed",
            "discover_traded_within_days": 28,
            "refetch_days": 7,  # one page per contract a week keeps its whole open 28-day window
            "max_discovered_per_run": 150,
        },
    ),
    SourceSpec(
        id="uzex_contracts",
        name="uzex.uz: shartnomalar ro‘yxati (ContractsSumNew) va bitimlar reyestri (Trade/List)",
        kind="http_public",
        provenance="observed_public",
        adapter="uzex_contracts",
        adapter_version="1",
        description=(
            "Birjaning ochiq shartnomalar ro‘yxati: shartnoma raqami, nomi (sotuvchi bilan), lot, o‘lchov birligi, "
            "bazis narxi. Bitimlar reyestri: so‘nggi taxminan bir haftadagi bitimlar (shartnoma raqami, markasi, "
            "birligi, sanasi). Monitoring uchun shartnoma raqamlari va narx birligi shu ikki sahifadan olinadi."
        ),
        integration_state="connected",
        integration_note=(
            "robots.txt /Trade/ContractsSumNew va /Trade/List ga ruxsat beradi; sekundiga ko‘pi bilan 1 so‘rov."
        ),
        expected_cadence="P7D",
        homepage_url="https://uzex.uz/Trade/ContractsSumNew",
        license="Sayt ma’lumotidan foydalanilganda www.uzex.uz ga havola talab qilinadi",
        attribution=UZEX_ATTRIBUTION,
        file_kinds=(
            FileKind(
                "contracts_html",
                "html",
                ("Shartnoma raqami", "Nomi", "Lot", "O'lchov birligi", "Bazis narxi", "Omborning joylashuvi"),
                name_pattern=r"^contracts_sum_.*\.html$",
            ),
            FileKind(
                "deals_html",
                "html",
                (
                    "Shartnoma sanasi",
                    "Bitim raqami",
                    "Mahsulot narxi (so'm)",
                    "Shartnoma №",
                    "Mahsulot markasi",
                    "Miqdori",
                    "O'lchov birligi",
                    "Shartnoma turi",
                    "Bitimning bajarilish holati",
                ),  # fmt: skip
                name_pattern=r"^trade_list_.*\.html$",
                notes=(
                    "Bitimlar reyestri (/Trade/List, taxminan bir haftalik oyna): qaysi shartnomalar savdoda, markasi, "
                    "birligi va eng yangi bitim sanasi. Qiymat ustuni o‘qilmaydi (birlik narxi yoki bitim summasi "
                    "ekani ko‘rsatilmagan)."
                ),
            ),
        ),
        datasets=(),
        config={
            "page_length": 1000,
            "listing_max_pages": 80,
            "max_register_pages": 15,
            "listing_every_days": 7,  # the daily collector's cadence for the ContractsSumNew listing
            "register_every_days": 3,  # and for the deal register (a window of about one week)
        },
    ),
    SourceSpec(
        id="uzex_weekly_quotes",
        name="uzex.uz: haftalik kotirovkalar (WeeklyQuotes)",
        kind="http_public",
        provenance="observed_public",
        adapter="uzex_weekly_quotes",
        adapter_version="1",
        description=(
            "Birjaning haftalik kotirovkalari: mahsulot, joriy narx, o‘zgarish; ichki va eksport. Mahsulot darajasidagi "
            "ma’lumot, sotuvchi darajasida emas. Faqat oxirgi 4 hafta ochiq; tarix bugundan boshlab yig‘iladi. Jadval "
            "narx birligini ko‘rsatmaydi."
        ),
        integration_state="connected",
        integration_note="robots.txt /WeeklyQuotes ga ruxsat beradi; sekundiga ko‘pi bilan 1 so‘rov.",
        expected_cadence="P7D",
        homepage_url="https://uzex.uz/WeeklyQuotes",
        license="Sayt ma’lumotidan foydalanilganda www.uzex.uz ga havola talab qilinadi",
        attribution=UZEX_ATTRIBUTION,
        file_kinds=(
            FileKind(
                "weekly_quotes_html",
                "html",
                (
                    "№",
                    "Tovar nomi",
                    "Joriy narx",
                    "Narx o'zgarishi",
                    "O'zgarish, %",
                    "Boshlanish sanasi",
                    "Tugash sanasi",
                ),
                name_pattern=r"^weekly_quotes_.*\.html$",
            ),
        ),  # fmt: skip
        datasets=(
            Dataset(
                "uzex_weekly_quotes",
                "uzex.uz haftalik kotirovkalari (mahsulot darajasi)",
                "posted_offer_prices",
                "week",
                (
                    "Mahsulot darajasidagi haftalik kotirovka, sotuvchi darajasida emas.",
                    "Birlik ko‘rsatilmagan: nomida birlik yozilmagan qatorlar 'birlik ko‘rsatilmagan' deb saqlanadi.",
                    UZEX_ATTRIBUTION,
                ),
            ),
        ),
    ),
    SourceSpec(
        id="siat_3780",
        name="SIAT 3780: Toshkent bozorlaridagi o‘rtacha narxlar",
        kind="http_public",
        provenance="aggregated_observations",
        adapter="siat_3780",
        adapter_version="1",
        description=(
            "Milliy statistika qo‘mitasi: Toshkent shahri bozorlaridagi ayrim tovarlarning oylik o‘rtacha narxlari. "
            "Toifa o‘rtachasi: sotuvchi va SKU yo‘q. Nol qiymat yo‘q ma’lumot hisoblanadi."
        ),
        integration_state="connected",
        expected_cadence="P1M",
        homepage_url="https://siat.stat.uz/data/3780/",
        license="Rasmiy statistika (siat.stat.uz)",
        file_kinds=(
            FileKind(
                "siat_csv",
                "csv",
                ("Code", "Klassifikator", "Klassifikator_ru", "Klassifikator_en", "Klassifikator_uzc"),
                column_patterns=(r"^\d{4}-M\d{2}$",),
                name_pattern=r"^siat-3780.*\.csv$",
            ),
        ),
        datasets=(
            Dataset(
                "siat_3780",
                "SIAT: Toshkent bozorlaridagi o‘rtacha narxlar (oylik)",
                "average_market_prices",
                "month",
                (
                    "O‘lchov birligi SIAT metama’lumotidan: '1 kg so‘mda'; nomida '(1 litr)' yoki '(10 dona)' "
                    "yozilgan tovarlar o‘sha birlikda.",
                    "Toifa o‘rtachasi: sotuvchi nazorat guruhi sifatida ishlatilmaydi.",
                ),
            ),
        ),
        config={
            "csv_url": "https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_3780.csv",
            "unit_statement": "O‘lchov birligi: 1 kg so‘mda",
            "unit_statement_url": "https://siat.stat.uz/data/3780/",
            "unit_statement_checked": "2026-12-02",
        },
        reference_files=(("siat-3780-2026-11-16.csv", "siat_csv"),),
    ),
    SourceSpec(
        id="narxtahlil_districts",
        name="narxtahlil.uz: Toshkent tumanlaridagi haftalik narxlar",
        kind="http_public",
        provenance="aggregated_observations",
        adapter="narxtahlil_districts",
        adapter_version="1",
        description=(
            "Toshkent tumanlari bo‘yicha haftalik o‘rtacha chakana narxlar (jamoa yig‘gan nusxa). Tuman o‘rtachasi, "
            "sotuvchi emas. Manba narx birligini ko‘rsatmaydi."
        ),
        integration_state="manual_upload",
        integration_note=(
            "Jonli yuklash yo‘q: narxtahlil.uz robots.txt /api/ yo‘lini taqiqlaydi (haftalik Excel shu yo‘lda). "
            "Faqat saqlangan nusxa o‘qiladi."
        ),
        expected_cadence="P7D",
        homepage_url="https://www.narxtahlil.uz/",
        license=None,
        file_kinds=(
            FileKind(
                "district_csv",
                "csv",
                ("sana", "tuman", "mahsulot", "manba_ustuni", "qiymat", "manba"),
                name_pattern=r"^tuman-.*\.csv$",
            ),
        ),
        datasets=(
            Dataset(
                "narxtahlil_districts",
                "narxtahlil.uz: tuman o‘rtacha narxlari (haftalik)",
                "district_retail_prices",
                "week",
                ("Tuman o‘rtachasi; birlik ko‘rsatilmagan.",),
            ),
        ),
        reference_files=(("tuman-kuzatuv.csv", "district_csv"),),
    ),
    SourceSpec(
        id="narxstat_weekly",
        name="narx.stat.uz: hududlar bo‘yicha haftalik narxlar",
        kind="http_public",
        provenance="aggregated_observations",
        adapter="narxstat_weekly",
        adapter_version="1",
        description=(
            "Milliy statistika qo‘mitasining narx.stat.uz «To‘liq narx to‘plami»: 37 mahsulotning haftalik o‘rtacha "
            "narxi, 14 hudud va ularning tumanlari bo‘yicha. Hudud yoki tuman o‘rtachasi, sotuvchi emas; birlik "
            "faylning «birlik» ustunidan."
        ),
        integration_state="manual_upload",
        integration_note=(
            "Jonli yuklash yo‘q: narx.stat.uz CSV faylini /api/ orqali yaratadi, robots.txt esa /api/ ni botlarga "
            "taqiqlaydi. Fayllarni inson brauzerda yuklab oladi; tizim ularni o‘zgartirmasdan sha256 bilan saqlaydi."
        ),
        expected_cadence="P7D",
        homepage_url="https://narx.stat.uz/data",
        license="Litsenziya ko‘rsatilmagan (02.12.2026 tekshirildi): manba sifatida narx.stat.uz ko‘rsatiladi",
        attribution="narx.stat.uz",
        file_kinds=(
            FileKind(
                "narxstat_weekly_csv",
                "csv",
                (
                    "sana",
                    "mahsulot_kodi",
                    "mahsulot",
                    "birlik",
                    "toifa",
                    "daraja",
                    "saoto",
                    "hudud",
                    "viloyat_saoto",
                    "viloyat",
                    "narx_som",
                ),
                name_pattern=r"(?i)^narx(?:tahlil|stat)?-\d{4}-\d{2}-\d{2}\.csv$",
            ),  # fmt: skip
        ),
        datasets=(
            Dataset(
                "narxstat_weekly",
                "narx.stat.uz: hudud va tuman o‘rtacha narxlari (haftalik)",
                "district_retail_prices",
                "week",
                (
                    "Hudud (viloyat) va tuman o‘rtacha narxlari; sotuvchi emas. Fayllarni inson narx.stat.uz/data "
                    "sahifasidan brauzerda yuklab olgan (02.12.2026).",
                    "Kuzatuv sanasi e’lon qilingan haftaning dushanbasi; e’lon kuni (chorshanba) izohda.",
                    "Haftalik qator: 4 haftalik (28 kun) o‘zgarish 716-qarordagi 30 kunlik qoida bilan bir xil emas.",
                    "1-navli bug‘doy unidan non «qolipli non» emas; yangi sog‘ilgan sut «sut (qadoqlangan)» emas: "
                    "716-ro‘yxatga bog‘lanishi «tekshirilishi kerak» deb belgilangan.",
                ),
            ),
        ),
    ),
    SourceSpec(
        id="cbu_rates",
        name="O‘zbekiston Markaziy banki: USD/UZS rasmiy kursi",
        kind="http_public",
        provenance="observed_public",
        adapter="cbu_rates",
        adapter_version="1",
        description="Markaziy bankning kunlik rasmiy USD/UZS kursi (cbu.uz arxivi, JSON).",
        integration_state="connected",
        expected_cadence="P1D",
        homepage_url="https://cbu.uz/uz/arkhiv-kursov-valyut/",
        license="Rasmiy ma’lumot (cbu.uz)",
        file_kinds=(
            FileKind(
                "cbu_csv", "csv", ("sana", "amal_sanasi", "usd_uzs", "manba"), name_pattern=r"^usd-.*\.csv$"
            ),
            FileKind(
                "cbu_json",
                "json",
                ("Ccy", "Rate", "Date"),
                column_patterns=(r"^(id|Code|Nominal|Diff|CcyNm_[A-Z]{2,3})$",),  # the API's other keys
                name_pattern=r"^cbu_usd_.*\.json$",
            ),
        ),
        datasets=(Dataset("cbu_rates", "MB rasmiy kursi: USD/UZS", "exchange_rates", "day"),),
        config={"backfill_from": "2024-01-01", "max_days_per_run": 400},
        reference_files=(("usd-iyul-2024.csv", "cbu_csv"),),
    ),
    SourceSpec(
        id="cbu_base_rate",
        name="O‘zbekiston Markaziy banki: asosiy stavka",
        kind="http_public",
        provenance="observed_public",
        adapter="regulatory",
        adapter_version="1",
        description=(
            "Markaziy bankning asosiy stavkasi tarixi (cbu.uz rasmiy jadvali). Normativ modul (reg.reference_rates) "
            "yuklaydi; 716-son qaror Nizomining 3-bandi chegarasi."
        ),
        integration_state="connected",
        expected_cadence="P1M",
        homepage_url="https://cbu.uz/uz/monetary-policy/refinancing-rate/",
        license="Rasmiy ma’lumot (cbu.uz)",
        file_kinds=(),
        datasets=(Dataset("cbu_base_rate", "MB asosiy stavkasi (% yillik)", "interest_rates", "day"),),
    ),
    SourceSpec(
        id="price_observation_csv",
        name="Narx kuzatuvlari CSV v1 (yuklash)",
        kind="upload_contract",
        provenance="observed_authorized",
        adapter="price_observation_csv",
        adapter_version="1",
        description=(
            "Hakam yoki tahlilchi yuklaydigan narx kuzatuvlari fayli (docs/data/PRICE_OBSERVATION_CSV.md). Har bir "
            "fayl o‘z ma’lumot sinfini e’lon qiladi; sinflar hech qachon aralashtirilmaydi."
        ),
        integration_state="manual_upload",
        expected_cadence="static",
        homepage_url=None,
        license=None,
        file_kinds=(
            FileKind(
                "price_observation_csv_v1",
                "csv",
                PRICE_CSV_V1,
                column_patterns=(r"^omil_(turi|izohi|manbasi)$",),  # v1.1: an optional documented event
                name_pattern=r".*\.csv$",
            ),
        ),
        datasets=(),
    ),
    SourceSpec(
        id="soliq_fiscal",
        name="Soliq: fiskal cheklar (FAIR PRICE, keshbek)",
        kind="authorized_api",
        provenance="observed_authorized",
        adapter="none",
        adapter_version="0",
        description=(
            "Onlayn nazorat-kassa mashinalarining fiskal cheklari: chek satrlari, birlik narxi va miqdor. Faqat "
            "ruxsat etilgan kirish bilan olinadi."
        ),
        integration_state="awaiting_authorization",
        expected_cadence="P1D",
        homepage_url=None,
        license=None,
        file_kinds=(),
        datasets=(),
        integration_note=(
            "Integratsiya yo‘q; import formati (fiscal_export v1) tayyor, kirish kutilmoqda. Shart: Soliq bilan "
            "ma’lumot almashish kelishuvi va API kirish huquqi. Shu shartsiz "
            "fiskal cheklar yaxlitligi (GAPS 01.F7) va keshbek namunasining siljishi (01.D6) baholanmaydi."
        ),
    ),
    SourceSpec(
        id="soliq_receipt_check",
        name="Soliq ochiq chek tekshiruvi: tahlilchi yuborgan cheklar (namuna, to‘liq qamrov emas)",
        kind="upload_contract",
        provenance="observed_public",
        adapter="none",
        adapter_version="0",
        description=(
            "Xaridor chekidagi QR havola orqali ochiladigan ochiq ofd.soliq.uz sahifasidan tahlilchi o‘z brauzerida "
            "ko‘chirib kiritgan chek satrlari. Bu tahlilchi yuborgan cheklar namunasi, bozorni to‘liq qamramaydi."
        ),
        integration_state="manual_upload",
        expected_cadence="static",
        homepage_url="https://ofd.soliq.uz/",
        license="Foydalanish shartlari topilmadi (02.12.2026 tekshirildi)",
        file_kinds=(),
        datasets=(),
        integration_note=(
            "Server ofd.soliq.uz sahifalarini hech qachon ochmaydi: sahifa ma’lumoti hujjatlashtirilmagan, imzo bilan "
            "himoyalangan so‘rovdan keladi, uni takrorlash kirish nazoratini aylanib o‘tish bo‘lardi. Tahlilchi QR "
            "havolani joylaydi, sahifani o‘z brauzerida ochib satrlarni kiritadi va tasdiqlaydi; havola va saqlangan "
            "ko‘chirma dalil bo‘ladi (docs/data/FISCAL_RECEIPTS.md, 3-bo‘lim; fiscal moduli). Bunday chek hech qachon "
            "«tasdiqlangan» bo‘lmaydi: bu tahlilchining tasdig‘i, organ tekshiruvi emas."
        ),
    ),
)
SOURCES_BY_ID = {s.id: s for s in SOURCES}


def file_kind(source_id: str, kind: str) -> FileKind:
    for fk in SOURCES_BY_ID[source_id].file_kinds:
        if fk.kind == kind:
            return fk
    raise KeyError(f"{source_id} has no file kind {kind}")


def detect_kind(source_id: str, original_name: str) -> str | None:
    import re

    for fk in SOURCES_BY_ID[source_id].file_kinds:
        if fk.name_pattern and re.match(fk.name_pattern, original_name):
            return fk.kind
    kinds = SOURCES_BY_ID[source_id].file_kinds
    return kinds[0].kind if len(kinds) == 1 else None
