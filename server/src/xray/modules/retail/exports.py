"""`retail_export v1`: the CSV an authorized retailer export is uploaded in (docs/data/RETAIL.md).

One file is one retailer's listing, one row per product and branch (or per product for a chain- or region-level
price) and observation date. The parser is pure: it returns the rows it accepted, the row errors by line, and a fatal
reason when the file as a whole is unusable (wrong encoding, missing columns, several retailers). A fatal file is
still a stored attempt (status failed): its products' expected listings become COLLECTION_FAILED, never unavailable.

Personal data: the contract has no personal field. Columns outside the contract are ignored and never stored; their
names only enter the schema fingerprint, so a changed export layout is detected.
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from xray.contracts.retail import STATED_AVAILABILITY, ContractColumnOut, RetailContractOut
from xray.core.timeutil import TASHKENT
from xray.modules.sources.regions import REGIONS

REQUIRED = ("observed_at", "retailer_id", "source_sku", "product_name", "geographic_scope", "currency",
            "availability_status")  # fmt: skip
OPTIONAL = ("owner_id", "branch_id", "region_id", "gtin", "brand", "package_quantity", "package_unit",
            "regular_price", "promotional_price", "promotion_start", "promotion_end", "source_reference",
            "collected_at")  # fmt: skip
COLUMNS = REQUIRED + OPTIONAL
SCOPES = ("branch", "chain", "region")
REGION_IDS = frozenset(r.id for r in REGIONS)
MAX_ERRORS = 50
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Row:
    line: int
    observed_at: datetime
    retailer_id: str
    source_sku: str
    product_name: str
    scope: str
    branch_key: str
    region_id: str | None
    owner_id: str | None
    gtin: str | None
    brand: str | None
    package_quantity: str | None
    package_unit: str | None
    regular_price: Decimal | None
    promotional_price: Decimal | None
    promotion_status: str
    promotion_start: date | None
    promotion_end: date | None
    availability_status: str
    currency: str
    source_reference: str | None
    collected_at: datetime | None


@dataclass
class Parsed:
    header: list[str]
    fingerprint: str
    rows: list[Row] = field(default_factory=list)
    errors: list[tuple[int, str, str]] = field(default_factory=list)  # (line, code, message_uz)
    rejected: int = 0
    fatal: str | None = None
    ignored_columns: list[str] = field(default_factory=list)

    @property
    def retailer_id(self) -> str | None:
        return self.rows[0].retailer_id if self.rows else None


class RowError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def fingerprint(header: list[str]) -> str:
    return hashlib.sha256("\x1f".join(sorted(h.strip().lower() for h in header)).encode()).hexdigest()


def _money(text: str, name: str) -> Decimal | None:
    if not text:
        return None
    try:
        value = Decimal(text.replace(" ", "").replace(",", "."))
    except InvalidOperation as exc:
        raise RowError("price_unreadable", f"{name}: son emas ({text})") from exc
    if not value.is_finite() or value <= 0:
        raise RowError("price_not_positive", f"{name}: musbat bo‘lishi kerak")
    if value != value.quantize(CENT):
        raise RowError("price_precision", f"{name}: ko‘pi bilan 2 kasr")
    return value


def _when(text: str, name: str, *, required: bool) -> datetime | None:
    if not text:
        if required:
            raise RowError("missing_value", f"{name} bo‘sh")
        return None
    try:
        if len(text) == 10:
            return datetime.combine(date.fromisoformat(text), time(12, 0), tzinfo=TASHKENT)
        value = datetime.fromisoformat(text)
    except ValueError as exc:
        raise RowError("date_unreadable", f"{name}: ISO sana yoki vaqt emas ({text})") from exc
    if value.tzinfo is None:
        raise RowError("timezone_missing", f"{name}: vaqt mintaqasi ko‘rsatilmagan (masalan +05:00)")
    return value


def _day(text: str, name: str) -> date | None:
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise RowError("date_unreadable", f"{name}: YYYY-MM-DD emas ({text})") from exc


def _row(line: int, v: dict[str, str]) -> Row:
    for name in REQUIRED:
        if not v.get(name):
            raise RowError("missing_value", f"{name} bo‘sh")
    scope = v["geographic_scope"]
    if scope not in SCOPES:
        raise RowError("scope_unknown", "geographic_scope: branch, chain yoki region")
    branch = v.get("branch_id", "")
    if (scope == "branch") != bool(branch):
        raise RowError("branch_scope", "branch_id faqat geographic_scope=branch bo‘lganda va shunda majburiy: "
                       "tarmoq narxi filiallarga tarqatilmaydi")  # fmt: skip
    region = v.get("region_id") or None
    if region is not None and region not in REGION_IDS:
        raise RowError("region_unknown", f"region_id ma’lum emas: {region}")
    if scope == "region" and region is None:
        raise RowError("region_missing", "geographic_scope=region uchun region_id majburiy")
    if v["currency"] != "UZS":
        raise RowError("currency", "Valyuta UZS bo‘lishi kerak")
    status = v["availability_status"]
    if status not in STATED_AVAILABILITY:
        raise RowError("availability_unknown", "availability_status: " + ", ".join(STATED_AVAILABILITY)
                       + " (NOT_LISTED va COLLECTION_FAILED manba tomonidan berilmaydi)")  # fmt: skip
    regular = _money(v.get("regular_price", ""), "regular_price")
    promo = _money(v.get("promotional_price", ""), "promotional_price")
    if promo is not None and regular is not None and promo > regular:
        raise RowError("promo_above_regular", "promotional_price regular_price dan katta")
    if status in ("AVAILABLE", "LIMITED_AVAILABILITY") and regular is None and promo is None:
        raise RowError("price_missing", "Mavjud mahsulot uchun narx yo‘q")
    start, end = (
        _day(v.get("promotion_start", ""), "promotion_start"),
        _day(v.get("promotion_end", ""), "promotion_end"),
    )
    if start and end and start > end:
        raise RowError("promotion_dates", "promotion_start promotion_end dan keyin")
    if (start or end) and promo is None:
        raise RowError("promotion_without_price", "Aksiya sanalari bor, aksiya narxi yo‘q")
    quantity = v.get("package_quantity", "")
    if quantity:
        try:
            q = Decimal(quantity.replace(",", "."))
        except InvalidOperation as exc:
            raise RowError("package_unreadable", f"package_quantity: son emas ({quantity})") from exc
        if not q.is_finite() or q <= 0 or q != q.quantize(Decimal("0.001")):
            raise RowError("package_unreadable", "package_quantity: musbat, ko‘pi bilan 3 kasr")
    observed = _when(v["observed_at"], "observed_at", required=True)
    assert observed is not None
    return Row(
        line=line, observed_at=observed, retailer_id=v["retailer_id"], source_sku=v["source_sku"],
        product_name=v["product_name"], scope=scope, branch_key=branch, region_id=region,
        owner_id=v.get("owner_id") or None, gtin=v.get("gtin") or None, brand=v.get("brand") or None,
        package_quantity=v.get("package_quantity") or None, package_unit=v.get("package_unit") or None,
        regular_price=regular, promotional_price=promo,
        promotion_status="promotion" if promo is not None else "regular" if regular is not None else "unknown",
        promotion_start=start, promotion_end=end, availability_status=status, currency="UZS",
        source_reference=v.get("source_reference") or None,
        collected_at=_when(v.get("collected_at", ""), "collected_at", required=False),
    )  # fmt: skip


def parse(data: bytes, retailer_id: str | None = None) -> Parsed:
    """`retailer_id`: the retailer the uploader declared; rows of another retailer are rejected. Without it the file
    must hold one retailer."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return Parsed([], "", fatal="Fayl UTF-8 emas")
    reader = csv.reader(io.StringIO(text))
    try:
        header = [h.strip() for h in next(reader)]
    except StopIteration:
        return Parsed([], "", fatal="Fayl bo‘sh")
    parsed = Parsed(header, fingerprint(header))
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        parsed.fatal = "Majburiy ustunlar yo‘q (sxema o‘zgargan): " + ", ".join(missing)
        return parsed
    parsed.ignored_columns = [h for h in header if h not in COLUMNS]
    seen: dict[tuple[str, str, date], Row] = {}
    conflicts: set[tuple[str, str, date]] = set()
    for line, values in enumerate(reader, start=2):
        if not any(cell.strip() for cell in values):
            continue
        v = {h: (values[i].strip() if i < len(values) else "") for i, h in enumerate(header) if h in COLUMNS}
        try:
            row = _row(line, v)
            if retailer_id is not None and row.retailer_id != retailer_id:
                raise RowError(
                    "retailer_mismatch", f"retailer_id {row.retailer_id}: yuklashda {retailer_id} tanlangan"
                )
        except RowError as exc:
            parsed.rejected += 1
            if len(parsed.errors) < MAX_ERRORS:
                parsed.errors.append((line, exc.code, str(exc)))
            continue
        key = (row.source_sku, row.branch_key, row.observed_at.astimezone(TASHKENT).date())
        if key in seen:
            first = seen[key]
            same = (first.regular_price, first.promotional_price, first.availability_status) == (
                row.regular_price, row.promotional_price, row.availability_status)  # fmt: skip
            parsed.rejected += 1
            if len(parsed.errors) < MAX_ERRORS:
                parsed.errors.append((line, "duplicate" if same else "duplicate_conflict",
                                      f"{line}-qator {first.line}-qatorni takrorlaydi"
                                      + ("" if same else " va undan farq qiladi: ikkalasi chiqarildi")))  # fmt: skip
            if not same:
                conflicts.add(key)
            continue
        seen[key] = row
        parsed.rows.append(row)
    if conflicts:
        kept = [r for r in parsed.rows
                if (r.source_sku, r.branch_key, r.observed_at.astimezone(TASHKENT).date()) not in conflicts]  # fmt: skip
        parsed.rejected += len(parsed.rows) - len(kept)
        parsed.rows = kept
    retailers = {r.retailer_id for r in parsed.rows}
    if len(retailers) > 1:
        parsed.fatal = "Bitta faylda bitta chakana tarmoq bo‘lishi kerak: " + ", ".join(sorted(retailers))
        parsed.rows = []
    elif not parsed.rows and not parsed.fatal:
        parsed.fatal = "Qabul qilingan qator yo‘q"
    return parsed


DESCRIPTIONS = {
    "observed_at": "Narx va mavjudlik kuzatilgan vaqt (ISO; sana yoki +05:00 bilan vaqt)",
    "retailer_id": "Chakana tarmoq kodi (faylda bitta)",
    "source_sku": "Tarmoqning o‘z mahsulot kodi",
    "product_name": "Tarmoqdagi nom, o‘zgarishsiz (lotin, kirill yoki rus)",
    "geographic_scope": "branch: filial narxi; chain: butun tarmoq katalogi; region: hudud katalogi",
    "currency": "UZS",
    "availability_status": "Manba aytgan holat",
    "owner_id": "Mustaqil iqtisodiy egasi (ma’lum bo‘lsa)",
    "branch_id": "Filial kodi (faqat branch uchun)",
    "region_id": "Hudud kodi (region uchun majburiy)",
    "gtin": "Shtrix-kod (GTIN-8/12/13/14)",
    "brand": "Brend",
    "package_quantity": "Qadoq miqdori",
    "package_unit": "Qadoq birligi (kg, g, l, ml, dona)",
    "regular_price": "Odatiy narx, so‘m",
    "promotional_price": "Aksiya narxi, so‘m (bo‘lsa)",
    "promotion_start": "Aksiya boshlanishi (YYYY-MM-DD)",
    "promotion_end": "Aksiya tugashi (YYYY-MM-DD)",
    "source_reference": "Manbadagi havola yoki hujjat",
    "collected_at": "Yig‘ilgan vaqt (ISO, +05:00 bilan)",
}


def contract() -> RetailContractOut:
    values = {
        "geographic_scope": list(SCOPES),
        "currency": ["UZS"],
        "availability_status": list(STATED_AVAILABILITY),
    }
    return RetailContractOut(
        format_version="retail_export v1",
        encoding="UTF-8, vergul bilan ajratilgan, birinchi qator sarlavha",
        columns=[
            ContractColumnOut(
                name=c,
                required=c in REQUIRED,
                type="text",
                description_uz=DESCRIPTIONS[c],
                values=values.get(c, []),
            )  # fmt: skip
            for c in COLUMNS
        ],
        rules_uz=[
            "Bitta fayl: bitta chakana tarmoqning ro‘yxati; to‘liq ro‘yxat ekanligini yuklovchi belgilaydi.",
            "Tarmoq yoki hudud narxi filiallarga tarqatilmaydi.",
            "NOT_LISTED va COLLECTION_FAILED manbadan olinmaydi: ular yig‘ish urinishlaridan chiqariladi.",
            "Bir mahsulot, filial va kun uchun ikki xil qator: ikkalasi chiqariladi.",
            "Shartnomadan tashqari ustunlar saqlanmaydi; ular faqat sxema izida hisobga olinadi.",
        ],
    )
