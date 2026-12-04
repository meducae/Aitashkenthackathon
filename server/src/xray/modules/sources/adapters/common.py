"""Records every public-source adapter produces, and the helpers they share.

An adapter turns one stored file into a `Parsed`: typed price, factor and contract records plus per-record errors with
line numbers. Ingestion uses it to validate and count; the snapshot builder uses the same parse to load the rows, so a
file is always read one way. Prices keep the published value (`raw_value`, `published_unit`) and the value per
normalized unit (`price`, `unit`): t (kg converted), l, pcs, m, m2, m3, or `unknown` when the source states none.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from xray.modules.sources import names
from xray.modules.sources import products as catalog

UNKNOWN_UNIT = "unknown"
UNKNOWN_UNIT_LABEL = "so‘m (birlik ko‘rsatilmagan)"
UNIT_LABELS = {
    "t": "so‘m/t",
    "l": "so‘m/l",
    "pcs": "so‘m/dona",
    "m": "so‘m/m",
    "m2": "so‘m/m²",
    "m3": "so‘m/m³",
}
# Published unit -> (normalized unit, factor converting a quantity in the published unit to the normalized unit).
UNITS: dict[str, tuple[str, Decimal]] = {
    "тонна": ("t", Decimal(1)),
    "t": ("t", Decimal(1)),
    "килограмм": ("t", Decimal("0.001")),
    "kg": ("t", Decimal("0.001")),
    "литр": ("l", Decimal(1)),
    "l": ("l", Decimal(1)),
    "штука": ("pcs", Decimal(1)),
    "pcs": ("pcs", Decimal(1)),
    "метр": ("m", Decimal(1)),
    "m": ("m", Decimal(1)),
    "кв.метр": ("m2", Decimal(1)),
    "кв.м": ("m2", Decimal(1)),
    "m2": ("m2", Decimal(1)),
    "куб.метр": ("m3", Decimal(1)),
    "m3": ("m3", Decimal(1)),
}


def unit_label(unit: str) -> str:
    return UNIT_LABELS.get(unit, UNKNOWN_UNIT_LABEL)


def price_per_normalized_unit(
    value: Decimal, published_unit: str | None, per: Decimal = Decimal(1)
) -> tuple[Decimal, str]:
    """A price per `per` published units -> (price per normalized unit, normalized unit); unknown units pass through."""
    if not published_unit or published_unit not in UNITS:
        return value, UNKNOWN_UNIT
    unit, factor = UNITS[published_unit]
    return value / (per * factor), unit


@dataclass
class RecordError:
    line: int | None
    code: str
    message: str
    excerpt: str | None = None


@dataclass
class PriceRecord:
    line: int  # CSV: the file's line number as an editor shows it (header = 1); HTML: row number in the page
    obs_date: date
    freq: str  # day | week | month
    entity_id: str
    entity_label: str
    entity_type: str  # enterprise | market_aggregate | city_aggregate | district_aggregate
    real_identity: bool
    product_id: str | None  # None: no defensible mapping; kept in ref.*, not in obs.*
    product_name: str  # the published product name
    spec_label: str
    spec_key: str  # normalized comparability text that goes into product_key
    unit: str  # normalized unit or 'unknown'
    price_type: str
    price: Decimal  # per normalized unit (or as published when the unit is unknown)
    raw_value: str
    published_unit: str  # e.g. 'so‘m/kg', 'so‘m (1 litr)', 'сум'
    market_type: str
    series_id: str  # stable id of the published series (ref.series)
    owner_id: str | None = None
    owner_verified: bool = False
    region_id: str | None = None
    district: str | None = None
    quantity: Decimal | None = None
    segment: str | None = None
    contract_type: str | None = None
    source_url: str | None = None
    key: tuple[str, ...] = ()  # identity across files: the newest file wins for the same key
    notes: dict[str, str] = field(default_factory=dict)
    # A documented event the source states for this observation (CSV v1.1 omil_turi/omil_izohi/omil_manbasi); kept
    # only when a note and its source are both stated.
    event_type: str | None = None
    event_note: str | None = None
    event_source: str | None = None
    # The source's own words for the product when spec_label adds ours (narxtahlil: the column header). None:
    # spec_label is the source's text. Display labels are made from it (sources/labels.py).
    source_text: str | None = None
    # Where in the source the value sits, when the source states it (obs.observation_evidence, contract 2.4.0): the
    # territory code it gives (narx.stat.uz saoto) and the column the value was read from.
    soato: str | None = None
    source_column: str | None = None


@dataclass
class FactorRecord:
    line: int
    factor_id: str
    obs_date: date
    value: Decimal
    unit: str
    source_url: str | None
    freq: str = "day"


@dataclass
class ContractRecord:
    line: int
    contract_id: str
    name: str
    seller: str
    lot: str
    unit_raw: str
    base_price: Decimal | None
    warehouse: str
    product_id: str | None
    last_deal: date | None = (
        None  # the deal register (Trade/List) only: date of the contract's newest deal on the page
    )


@dataclass
class Parsed:
    columns: list[str]
    encoding: str
    rows: int
    prices: list[PriceRecord] = field(default_factory=list)
    factors: list[FactorRecord] = field(default_factory=list)
    contracts: list[ContractRecord] = field(default_factory=list)
    errors: list[RecordError] = field(default_factory=list)
    meta: dict[str, str] = field(default_factory=dict)
    # Published cells that are missing values (SIAT zeros): (series_id, period, raw value, line); never prices.
    missing: list[tuple[str, date, str, int]] = field(default_factory=list)


def product_key(
    product_id: str, spec_key: str, unit: str, segment: str = "", form: str = "", auction: str = ""
) -> str:
    """'<product_id>~<8 hex>' over the product, its comparability spec and the normalized unit (contract 2.x). An
    auction type, when given, is part of the identity (a reverse auction's prices are not an english auction's)."""
    joined = "\x1f".join((product_id, spec_key, segment, form, unit, *((auction,) if auction else ())))
    return f"{product_id}~{hashlib.sha256(joined.encode('utf-8')).hexdigest()[:8]}"


_LATIN_LOOKALIKES = str.maketrans("aceopxyACEHKMOPTXBy", "асеорхуАСЕНКМОРТХВу")
_CYRILLIC = re.compile("[а-яёўқғҳА-ЯЁЎҚҒҲ]")


def spec_text(text: str) -> str:
    """Comparable form of a published specification: Latin look-alikes inside Cyrillic words made Cyrillic, then
    script-folded to Latin, lower case, punctuation collapsed. 'Сахар-пеcок ТС 2' (Latin c) == 'Сахар-песок ТС-2'."""
    words = [w.translate(_LATIN_LOOKALIKES) if _CYRILLIC.search(w) else w for w in text.split()]
    folded = names.fold_script(" ".join(words)).lower()
    folded = re.sub(r"(?<=[a-z])-(?=\d)", " ", folded)
    return re.sub(r"[^0-9a-z']+", " ", folded).strip()


_DECIMAL = re.compile(r"(?<=\d)[.,](?=\d)")


def spec_key_text(text: str) -> str:
    """Identity form of a free-text specification (it goes into product keys, series ids and row keys): spec_text
    with every space and punctuation mark removed, so a cosmetic respacing at the source keeps one key. uzex.uz wrote
    "Bug‘doy uni 2 nаv" until 26.10 and "Bug‘doy uni2 nаv" from 02.11; both give "bug'doyuni2nav". A decimal
    separator between digits stays as ".", so "2,5" never becomes "25". Labels keep the verbatim text."""
    return ".".join(spec_text(part).replace(" ", "") for part in _DECIMAL.split(text))


_LEGAL_FORMS = r"ООО с УИК|ООО|ОАО|АО|АЖ|МЧЖ|ЧП|УП|ИП|СП|ХК|ҚК|MChJ|MCHJ|OOO|AJ|QK|XK|AO|JSC|LLC"


_QUOTED_END = re.compile(r"(?:«[^«»]+»|\"[^\"]+\"|“[^“”]+”)$")
# A word of a Latin seller name: capitalised and without digits ("Indorama", "QARSHI"), or a connector. Lower-case
# words ("industry"), words with a digit (grades such as "M400", "D20", "2081") and Cyrillic ones end the name; a
# name with digits ("PAYARIQ 7777") is then unknown rather than taking a grade with it.
_LATIN_NAME_WORD = re.compile(r"[A-Z][A-Za-z'‘’ʻʼ`&.\-\"«»“”]*|and|va|&")
_NAME_START = re.compile(r"[\"«“]?[A-Z]")
_ANY_LETTER = re.compile(r"[^\W\d_]")


def _name_before_suffix_form(head: str) -> int | None:
    """Where the seller's name starts when the legal form follows it ('Пшеница 3-класс «DAFNA IFORI» МЧЖ',
    'Пшеница 3-класс DJURAYEV DJURA BIZNES MCHJ'): a quoted name, else the run of Latin name words before the form,
    starting at a capitalised word. None when neither is there, or when no specification would be left (an all-Latin
    name such as 'AVTOBENZIN AI-80 NEFTGAZ MCHJ' cannot be split safely)."""
    head = head.rstrip()
    quoted = _QUOTED_END.search(head)
    start = quoted.start() if quoted else None
    if start is None:
        run: list[re.Match[str]] = []
        for word in reversed(list(re.finditer(r"\S+", head))):
            if not _LATIN_NAME_WORD.fullmatch(word.group(0)):
                break
            run.insert(0, word)
        while run and not _NAME_START.match(run[0].group(0)):
            run.pop(0)
        start = run[0].start() if run else None
    if start is None or not _ANY_LETTER.search(head[:start]):
        return None
    return start


_FORM_AT = re.compile(rf"(?:,\s*|\s)((?:{_LEGAL_FORMS})\b\.?)")


def _seller_before_form(head: str, form: str, trailing: str) -> tuple[str, str]:
    """A legal form after the seller's name: (specification, name and form), or (specification, "") when the name
    cannot be told from the specification. Text after the form ("(тип сделки-Форвард)") stays in the specification."""
    start = _name_before_suffix_form(head)
    spec = (head if start is None else head[:start]).strip(" ,")
    if trailing:
        spec = f"{spec} {trailing}"
    return spec, "" if start is None else f"{head[start:].strip()} {form}"


def split_seller(contract_name: str) -> tuple[str, str]:
    """(specification, seller) from a uzex.uz contract name such as 'Сахар-пеcок категории ТС 2 ООО Angren Shakar',
    'Портландцемент М400 Д0, АО "Кызылкумцемент"' or 'Карбамид ..., "Navoiyazot" AJ'. The seller is the text from the
    first legal-form word that a name follows. A form that ends the name, or is followed by a comma or a bracket
    ('... YOG-EKSTRAKSIYA AJ (тип сделки-Форвард)'), stands after the name: the seller is the name before it with the
    form. Without a form the seller is the text after the last comma; otherwise it is unknown (empty), never a bare
    legal form."""
    name = re.sub(r"\s+", " ", contract_name).strip()
    after_name: re.Match[str] | None = None
    for m in _FORM_AT.finditer(name):
        rest = name[m.end(1) :].strip()
        if rest and rest[0] not in ",;(":
            return name[: m.start()].strip(" ,"), name[m.start(1) :].strip()
        if not rest:
            return _seller_before_form(name[: m.start()], m.group(1), "")
        after_name = after_name or m
    if after_name:
        trailing = name[after_name.end(1) :].strip(" ,;")
        return _seller_before_form(name[: after_name.start()], after_name.group(1), trailing)
    cut = _last_separating_comma(name)
    if cut is not None:
        return name[:cut].strip(), name[cut + 1 :].strip()
    return name, ""


def _last_separating_comma(name: str) -> int | None:
    """The last comma that can separate a seller: outside brackets and not a decimal comma between digits. In
    'Карбамид марка Б (в 50кг мешках, состав не меньше 46,2% азота) Ф/х "Турон"' neither comma does (2026-12-03: the
    seller had read «2% азота) Ф/х "Турон"»), so the seller stays unknown rather than guessed."""
    depth, cut = 0, None
    for i, ch in enumerate(name):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(depth - 1, 0)
        elif (
            ch == ","
            and depth == 0
            and not (0 < i < len(name) - 1 and name[i - 1].isdigit() and name[i + 1].isdigit())
        ):
            cut = i
    return cut


_LEGAL_WORDS = re.compile(rf"\b(?:{_LEGAL_FORMS})\b|[\"«»“”]")


def entity_key(seller: str) -> str:
    """Stable entity id for a published seller name: legal forms and quotes dropped, script-folded, apostrophes kept
    out (names.loose_key). 'ООО Angren Shakar' == 'Angren Shakar'."""
    return names.loose_key(_LEGAL_WORDS.sub(" ", seller)) or names.loose_key(seller)


# Conservative product rules for published names (uzex.uz contract names, weekly quotes). The first match wins; a
# name that matches none stays unmapped and is kept only in ref.*, never guessed into a product.
NAME_RULES: tuple[tuple[str, str], ...] = (
    (r"^(?:сахар|шакар|shakar)", "sugar"),
    (r"^(?:пуццолановый |сульфат\w* |белый )?портландцемент|^цемент|^sement", "cement"),
    (r"^мука пшен|^мука\b|^bug.doy uni|^буғдой уни", "flour"),
    (r"^пшениц", "wheat"),
    (r"^ячмен", "barley"),
    (r"^масло хлоп", "cottonseed_oil"),
    (r"^масло подсолн", "sunflower_oil"),
    (r"^(?:а|a)vtobenzin|^автобензин|^бензин автомоб", "gasoline"),
    # fuel only: "Dizel moyi" (engine oil) has no catalogue product and stays unmapped (ref.* only)
    (r"^дизтоплив|^дизельн\w* топлив|^dizel\s+yo\S{1,3}lg", "diesel"),
    (r"^мазут", "mazut"),
    (r"^сжиженн\w* (?:углеводородн\w* )?газ|^suyultirilgan", "lpg"),
    (r"^битум", "bitumen"),
    (r"^карбамид", "urea"),
    (r"^аммиачн\w* селитр", "ammonium_nitrate"),
    (r"^полиэтилен", "polyethylene"),
    (r"^полипропилен", "polypropylene"),
    (r"^поливинилхлорид|^пвх\b", "pvc"),
    (r"^катод\w* мед|^медь катод", "copper_cathode"),
    (r"^арматур", "rebar"),
    (r"^рис\b", "rice"),
    (r"^шрот хлоп", "cotton_meal"),
    (r"^комбикорм", "feed"),
)
_NAME_RULES = tuple((re.compile(p, re.IGNORECASE), pid) for p, pid in NAME_RULES)


def product_for_name(name: str) -> str | None:
    lowered = re.sub(r"\s+", " ", name.strip().lower())
    for pattern, pid in _NAME_RULES:
        if pattern.search(lowered):
            return pid if pid in catalog.BY_ID else None
    return None


_NUMBER = re.compile(r"-?(?:[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+|[0-9]+)(?:[.,][0-9]+)?")
_CURRENCY_SUFFIX = re.compile(r"\s*(?:сум|сўм|so[‘'ʻ]m|uzs)\.?$", re.IGNORECASE)


def parse_decimal(text: str) -> Decimal:
    """An explicitly formatted number: optional minus, ASCII digits with optional space/NBSP thousand groups, at most
    one decimal comma or point, optionally a trailing currency word ('12 300 000,00', '12300000.00 сум',
    '1 651 985,49'). Anything else (ranges, footnotes, exponents, letters, other scripts' digits) raises ValueError,
    so a note cell is never read as a price."""
    cleaned = _CURRENCY_SUFFIX.sub("", text.strip())
    if not _NUMBER.fullmatch(cleaned):
        raise ValueError(f"not a number: {text!r}")
    return Decimal(re.sub(r"[ \u00a0\u202f]", "", cleaned).replace(",", "."))
