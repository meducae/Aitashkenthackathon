"""Analytical product catalogue and the attribute normalisation of the organizer registry.

Ported from the organizer-registry engine validated in `~/Desktop/UZEX(saralash)/uzex_engine/semantic/products.py`
(product catalogue keyed by TN VED code, the 271019 diesel/fuel-oil split, variant detection and the grade, class,
marka, size and type normalisers). There, every one of the 230 raw contract spellings maps onto a commodity and an
unmapped attribute value stops the build. The question-text patterns of that engine are not needed here and are left
out.

The catalogue is extended with the goods that the public sources and the regulatory registries name (SIAT 3780,
narxtahlil.uz districts, Registry B), so every observation of every dataset carries a `product_id` from one list.
A product_id names a commodity; comparability (grade, pack, unit, segment) is carried by the product_key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Variant:
    id: str
    ru: str
    uz: str
    raw_regex: str  # matched against the lower-cased raw contract product name


@dataclass(frozen=True)
class Product:
    id: str
    tnved: str | None
    ru: str
    uz: str
    uz_cyr: str
    group: str  # oziq-ovqat | yoqilg‘i | kimyo | qurilish | metall | qishloq xo‘jaligi | boshqa
    variants: tuple[Variant, ...] = field(default_factory=tuple)


_FOOD = "Oziq-ovqat"
_FUEL = "Yoqilg‘i va energetika"
_CHEM = "Kimyo va polimerlar"
_BUILD = "Qurilish materiallari"
_METAL = "Metallar"
_AGRI = "Qishloq xo‘jaligi xomashyosi"
_OTHER = "Boshqa sanoat mahsulotlari"
_FRUIT = "Meva-sabzavot"

# The organizer registry's 40 commodities (TN VED keyed), ported verbatim with a group label.
REGISTRY_PRODUCTS: tuple[Product, ...] = (
    Product("wheat", "100199", "Пшеница", "Bug‘doy", "Буғдой", _AGRI),
    Product("rice", "100630", "Рис", "Guruch", "Гуруч", _FOOD),
    Product("flour", "110100", "Мука", "Un", "Ун", _FOOD),
    Product("sunflower_oil", "151219", "Масло подсолнечное", "Kungaboqar yog‘i", "Кунгабоқар ёғи", _FOOD),
    Product("cottonseed_oil", "151229", "Масло хлопковое", "Paxta yog‘i", "Пахта ёғи", _FOOD),
    Product(
        "sugar",
        "170199",
        "Сахар",
        "Shakar",
        "Шакар",
        _FOOD,
        (
            Variant("sugar_white", "Сахар белый", "Oq shakar", r"сахар белый"),
            Variant("sugar_granulated", "Сахар-песок", "Shakar qumi", r"сахар-песок"),
        ),
    ),
    Product("drinking_water", "220190", "Вода питьевая", "Ichimlik suvi", "Ичимлик суви", _FOOD),
    Product("cotton_meal", "230610", "Шрот хлопковый", "Paxta shroti", "Пахта шроти", _AGRI),
    Product(
        "feed",
        "230990",
        "Комбикорм и кормосмесь",
        "Omuxta yem",
        "Омухта ем",
        _AGRI,
        (
            Variant("feed_compound", "Комбикорм", "Omuxta yem", r"комбикорм"),
            Variant("feed_mix", "Кормосмесь", "Yem aralashmasi", r"кормосмес"),
        ),
    ),
    Product("salt", "250100", "Соль пищевая", "Osh tuzi", "Ош тузи", _FOOD),
    Product("gypsum", "252020", "Гипс", "Gips", "Гипс", _BUILD),
    Product(
        "lime",
        "252210",
        "Известь",
        "Ohak",
        "Оҳак",
        _BUILD,
        (
            Variant("lime_quick", "Известь негашеная", "So‘ndirilmagan ohak", r"негашен"),
            Variant("lime_building", "Известь строительная", "Qurilish ohagi", r"известь строительн"),
        ),
    ),
    Product("cement", "252329", "Портландцемент", "Portlandsement", "Портландцемент", _BUILD),
    Product("gasoline", "271012", "Бензин", "Benzin", "Бензин", _FUEL),
    Product("diesel", "271019", "Дизельное топливо", "Dizel yoqilg‘isi", "Дизель ёқилғиси", _FUEL),
    Product("mazut", "271019", "Мазут", "Mazut", "Мазут", _FUEL),
    Product("lpg", "271112", "Сжиженный газ", "Suyultirilgan gaz", "Суюлтирилган газ", _FUEL),
    Product("bitumen", "271320", "Битум", "Bitum", "Битум", _FUEL),
    Product("argon", "280421", "Аргон", "Argon", "Аргон", _CHEM),
    Product("nitrogen", "280430", "Азот", "Azot", "Азот", _CHEM),
    Product("sulfuric_acid", "280700", "Кислота серная", "Sulfat kislotasi", "Сульфат кислотаси", _CHEM),
    Product("caustic_soda", "281511", "Сода каустическая", "Kaustik soda", "Каустик сода", _CHEM),
    Product("urea", "310210", "Карбамид", "Karbamid", "Карбамид", _CHEM),
    Product("ammonium_nitrate", "310230", "Аммиачная селитра", "Ammiak selitrasi", "Аммиак селитраси", _CHEM),
    Product("enamel", "320810", "Эмаль", "Emal", "Эмаль", _CHEM),
    Product("polyethylene", "390120", "Полиэтилен", "Polietilen", "Полиэтилен", _CHEM),
    Product("polypropylene", "390210", "Полипропилен", "Polipropilen", "Полипропилен", _CHEM),
    Product("pvc", "390410", "Поливинилхлорид", "Polivinilxlorid", "Поливинилхлорид", _CHEM),
    Product(
        "pe_pipe", "391721", "Трубы полиэтиленовые", "Polietilen quvurlar", "Полиэтилен қувурлар", _BUILD
    ),
    Product("lumber", "440711", "Пиломатериалы", "Yog‘och taxta", "Ёғоч тахта", _BUILD),
    Product("raw_cotton", "520100", "Хлопок-сырец", "Paxta xomashyosi", "Пахта хомашёси", _AGRI),
    Product("yarn", "520512", "Пряжа хлопчатобумажная", "Paxta kalavasi", "Пахта калаваси", _OTHER),
    Product("brick", "690410", "Кирпич", "G‘isht", "Ғишт", _BUILD),
    Product(
        "glass",
        "700529",
        "Стекло",
        "Shisha",
        "Шиша",
        _BUILD,
        (
            Variant("glass_sheet", "Стекло листовое", "List shisha", r"стекло листов"),
            Variant("glass_float", "Стекло флоат", "Float shisha", r"стекло флоат"),
        ),
    ),
    Product(
        "steel_sheet",
        "720853",
        "Лист стальной горячекатаный",
        "Issiq prokat po‘lat list",
        "Пўлат лист",
        _METAL,
    ),
    Product("rebar", "721420", "Арматура", "Armatura", "Арматура", _METAL),
    Product("wire", "721710", "Проволока арматурная", "Armatura simi", "Арматура сими", _METAL),
    Product("copper_cathode", "740311", "Катод медный", "Mis katod", "Мис катод", _METAL),
    Product(
        "aluminium_profile", "760421", "Профиль алюминиевый", "Alyuminiy profil", "Алюминий профил", _METAL
    ),
    Product("bearing", "848210", "Подшипник", "Podshipnik", "Подшипник", _OTHER),
    Product("cable", "854449", "Кабель силовой", "Kuch kabeli", "Куч кабели", _OTHER),
)

# Goods that only the public sources or the registries name. Labels are the sources' own (SIAT gives uz, ru, uzc).
EXTRA_PRODUCTS: tuple[Product, ...] = (
    Product("barley", None, "Ячмень", "Arpa", "Арпа", _AGRI),
    Product("corn", None, "Кукуруза", "Jo‘xori", "Жўҳори", _AGRI),
    Product("bran", None, "Отруби", "Kepak", "Кепак", _AGRI),
    Product("meal", None, "Шрот", "Shrot", "Шрот", _AGRI),
    Product("husk", None, "Шелуха", "Shulxa", "Шулха", _AGRI),
    Product("bread", None, "Хлеб", "Non", "Нон", _FOOD),
    Product("beef", None, "Говядина", "Mol go‘shti", "Мол гўшти", _FOOD),
    Product("mutton", None, "Баранина", "Qo‘y go‘shti", "Қўй гўшти", _FOOD),
    Product("poultry", None, "Мясо птицы", "Parranda go‘shti", "Парранда гўшти", _FOOD),
    Product("fish", None, "Рыба", "Baliq", "Балиқ", _FOOD),
    Product("milk_fresh", None, "Молоко свежее", "Yangi sog‘ilgan sut", "Янги соғилган сут", _FOOD),
    Product("milk_packaged", None, "Молоко (упакованное)", "Sut (qadoqlangan)", "Сут (қадоқланган)", _FOOD),
    Product("eggs", None, "Яйца", "Tuxum", "Тухум", _FOOD),
    Product("butter", None, "Масло сливочное", "Sariyog‘", "Сариёғ", _FOOD),
    Product("lemons", None, "Лимоны", "Limon", "Лимон", _FRUIT),
    Product("apples", None, "Яблоки", "Olma", "Олма", _FRUIT),
    Product("pears", None, "Груши", "Nok", "Нок", _FRUIT),
    Product("grapes", None, "Виноград", "Uzum", "Узум", _FRUIT),
    Product("watermelon", None, "Арбуз", "Tarvuz", "Тарвуз", _FRUIT),
    Product("melon", None, "Дыня", "Qovun", "Қовун", _FRUIT),
    Product("raisins", None, "Кишмиш", "Mayiz", "Майиз", _FRUIT),
    Product("cabbage", None, "Капуста", "Karam", "Карам", _FRUIT),
    Product("cucumbers", None, "Огурцы", "Bodring", "Бодринг", _FRUIT),
    Product("tomatoes", None, "Помидоры", "Pomidor", "Помидор", _FRUIT),
    Product("eggplant", None, "Баклажаны", "Baqlajon", "Бақлажон", _FRUIT),
    Product("bell_pepper", None, "Перец болгарский", "Bulg‘or qalampiri", "Булғор қалампири", _FRUIT),
    Product("pumpkin", None, "Тыква", "Qovoq", "Қовоқ", _FRUIT),
    Product("carrots", None, "Морковь", "Sabzi", "Сабзи", _FRUIT),
    Product("garlic", None, "Чеснок", "Sarimsoq", "Саримсоқ", _FRUIT),
    Product("onions", None, "Лук репчатый", "Piyoz", "Пиёз", _FRUIT),
    Product("potatoes", None, "Картофель", "Kartoshka", "Картошка", _FRUIT),
    Product("beans", None, "Фасоль", "Loviya", "Ловия", _FRUIT),
    Product("peas", None, "Горох", "No‘xat", "Нўхот", _FRUIT),
    Product("mung_beans", None, "Маш", "Mosh", "Мош", _FRUIT),
    Product(
        "methane", None, "Метан (компримированный газ)", "Metan (siqilgan gaz)", "Метан (сиқилган газ)", _FUEL
    ),
)

PRODUCTS: tuple[Product, ...] = REGISTRY_PRODUCTS + EXTRA_PRODUCTS
BY_ID: dict[str, Product] = {p.id: p for p in PRODUCTS}
_TNVED: dict[str, list[Product]] = {}
for _p in REGISTRY_PRODUCTS:
    assert _p.tnved is not None
    _TNVED.setdefault(_p.tnved, []).append(_p)


def product_id_for(tnved: str, raw_name: str) -> str:
    """Commodity of a registry contract from its TN VED code; 271019 is split by name (diesel vs fuel oil)."""
    candidates = _TNVED.get(tnved)
    if not candidates:
        raise KeyError(f"Unknown TN VED code {tnved!r}: add it to the product catalogue")
    if len(candidates) == 1:
        return candidates[0].id
    lowered = raw_name.lower()
    if tnved == "271019":
        if "мазут" in lowered:
            return "mazut"
        if "дизел" in lowered:
            return "diesel"
    raise KeyError(f"Cannot split TN VED {tnved!r} for name {raw_name!r}")


def variant_id_for(product_id: str, raw_name: str) -> str | None:
    lowered = raw_name.lower()
    for v in BY_ID[product_id].variants:
        if re.search(v.raw_regex, lowered):
            return v.id
    return None


# ------------------------------------------------------------------------------------------------------------------
# Attribute normalisation (ported). Every raw value maps to a canonical value; unmapped values raise at build time so
# a new spelling can never silently fall out of a comparison.
# ------------------------------------------------------------------------------------------------------------------
_GRADE_PATTERNS: tuple[tuple[str, str], ...] = (
    ("высший", r"(?:^|\s)(?:высш\w*\s+сорт\w*|в/с)(?:\s|$)"),
    ("3", r"(?:^|\s)(?:3[\s-]*сорт\w*|третий\s+сорт\w*|iii\s+сорт\w*)(?:\s|$)"),
    ("2", r"(?:^|\s)(?:2[\s-]*сорт\w*|второй\s+сорт\w*|ii\s+сорт\w*)(?:\s|$)"),
    ("1", r"(?:^|\s)(?:1[\s-]*сорт\w*|первый\s+сорт\w*|i\s+сорт\w*)(?:\s|$)"),
)
_CLASS_PATTERNS: tuple[tuple[str, str], ...] = (
    ("4", r"(?:^|\s)(?:4[\s-]*класс\w*|iv\s+класс\w*)(?:\s|$)"),
    ("3", r"(?:^|\s)(?:3[\s-]*класс\w*|iii\s+класс\w*)(?:\s|$)"),
    ("2", r"(?:^|\s)(?:2[\s-]*класс\w*|ii\s+класс\w*)(?:\s|$)"),
    ("1", r"(?:^|\s)(?:1[\s-]*класс\w*|i\s+класс\w*)(?:\s|$)"),
)
_MARKA_IN_NAME = re.compile(
    r"(АИ-\d+|ЦЕМ\s+[IV/А-ЯA-Z-]*\s*\d+,\d\s*Н|БНД\s*\d+/\d+|PP-\d+|HD-\d+|LL-\d+|PE-\d+|LD-\d+|SG-\d+"
    r"|М-\d+|Г-\d+|ДТ-[А-Я]-К5|ПФ-\d+|NE\s*\d+/\d+|М00К|М0К|ВР-1|КС-\d+|СТ3СП|ПБА|ПБТ|ВВГ\s*3Х[\d,]+)",
    re.IGNORECASE,
)
_SIZE_IN_NAME = re.compile(
    r"(Ø\s*\d+\s*мм|\d+[хx]\d+(?:[хx]\d+)?\s*мм|\b\d+\s*мм\b|\b\d+,\d+\s*л\b)", re.IGNORECASE
)
_TYPES = (
    "рафинированное дезодорированное",
    "обогащенная витаминно-минеральной смесью",
    "обрезные хвойных пород",
    "хлебопекарная",
    "тостированный",
    "дорожный",
    "рафинированное",
    "суспензионный",
    "техническая",
    "йодированная",
    "твердая",
)


def _grade_like(value: str, patterns: tuple[tuple[str, str], ...]) -> str | None:
    text = " " + re.sub(r"\s+", " ", value.lower()).strip() + " "
    for canon, pattern in patterns:
        if re.search(pattern, text):
            return canon
    return None


def normalize_grade(column_value: str, raw_name: str = "") -> str | None:
    """Canonical grade: '1', '2', '3' or 'высший'."""
    if column_value.strip():
        canon = _grade_like(column_value, _GRADE_PATTERNS)
        if canon is None:
            raise ValueError(f"Unmapped grade value {column_value!r}")
        return canon
    return _grade_like(raw_name, _GRADE_PATTERNS)


def normalize_class(column_value: str, raw_name: str = "") -> str | None:
    """Canonical class: '1'..'4', or a rebar class such as 'А500С'."""
    if column_value.strip():
        if column_value.strip().upper() in {"А500С", "A500C"}:
            return "А500С"
        canon = _grade_like(column_value, _CLASS_PATTERNS)
        if canon is None:
            raise ValueError(f"Unmapped class value {column_value!r}")
        return canon
    return _grade_like(raw_name, _CLASS_PATTERNS)


def _norm_marka_text(value: str) -> str:
    text = re.sub(r"\s+", " ", value.strip()).upper()
    text = re.sub(r"(\d,\d)\s*Н$", r"\1Н", text)  # ЦЕМ I 42,5 Н == ЦЕМ I 42,5Н
    return re.sub(r"\bNE\s*", "NE ", text)


def normalize_marka(column_value: str, raw_name: str = "") -> str | None:
    if column_value.strip():
        return _norm_marka_text(column_value)
    match = _MARKA_IN_NAME.search(raw_name)
    return _norm_marka_text(match.group(1)) if match else None


def _norm_size_text(value: str) -> str:
    return re.sub(r"\s+", "", value.strip()).lower().replace("x", "х").replace("ø", "Ø")


def normalize_size(column_value: str, raw_name: str = "") -> str | None:
    if column_value.strip():
        return _norm_size_text(column_value)
    match = _SIZE_IN_NAME.search(raw_name)
    return _norm_size_text(match.group(1)) if match else None


def normalize_type(column_value: str, raw_name: str = "") -> str | None:
    if column_value.strip():
        return re.sub(r"\s+", " ", column_value.strip()).lower()
    lowered = raw_name.lower()
    for candidate in _TYPES:
        if candidate in lowered:
            return candidate
    return None
