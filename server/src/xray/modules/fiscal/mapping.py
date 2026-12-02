"""The versioned import contract for authorized fiscal exports (fiscal_export v1, docs/data/FISCAL_RECEIPTS.md).

These are proposed internal field names, not confirmed Soliq fields: no export has been received. When a real export
arrives, a new mapping version maps its column names onto these canonical fields (ALIASES), so only the connector
changes; the canonical model, MXIK mapping and integrity rules stay the same for both input paths.

Formats:
  csv    one row per receipt line; the receipt's own fields repeat on each of its lines
  jsonl  one JSON object per line: record_type "receipt" (with nested "lines") or "verification"

Dropped at import, never stored, counted in the run statistics: cashback claims and any consumer data (phone numbers,
claimant ids, card numbers, buyer identifiers), cashier names, and every column the mapping does not know.
"""

from __future__ import annotations

from xray.contracts.fiscal import FieldDefinition, FiscalContract, MappingVersion

ACTIVE_VERSION = 1

RECEIPT_FIELDS: tuple[FieldDefinition, ...] = (
    FieldDefinition(name="fiscal_module_id", required=True, type="string",
                    description_uz="Fiskal modul (FM) raqami yoki terminal identifikatori; QR havoladagi `t`."),
    FieldDefinition(name="receipt_number", required=True, type="string",
                    description_uz="Chek raqami; QR havoladagi `r`."),
    FieldDefinition(name="fiscal_sign", required=True, type="string",
                    description_uz="Fiskal belgi; QR havoladagi `s`. Identifikatsiya: (FM, chek raqami, fiskal belgi)."),
    FieldDefinition(name="receipt_kind", required=True, type="enum",
                    description_uz="sale (Xarid) | refund (Qaytarish) | advance (Bo‘nak) | credit (Kredit) | "
                    "correction. Faqat sale narx kuzatuvi beradi.", example="sale"),
    FieldDefinition(name="purchased_at", required=True, type="datetime",
                    description_uz="Chek sanasi va vaqti, ISO 8601. UTC siljishisiz qiymat Toshkent vaqti deb o‘qiladi.",
                    example="2026-11-30T14:05:00+05:00"),
    FieldDefinition(name="merchant_tin", required=True, type="string", personal_data=True,
                    description_uz="Sotuvchi STIR (9 raqam) yoki YaTT JSHSHIR (14 raqam). Import paytida kalitli "
                    "taxallusga almashtiriladi, ochiq holda saqlanmaydi."),
    FieldDefinition(name="seller_kind", required=False, type="enum",
                    description_uz="legal_entity | individual_entrepreneur. 14 raqamli STIR har doim YaTT."),
    FieldDefinition(name="branch_code", required=False, type="string",
                    description_uz="Savdo nuqtasi (filial) kodi; kunlik qator filial bo‘yicha tuziladi."),
    FieldDefinition(name="region_id", required=False, type="string",
                    description_uz="Hudud identifikatori (norm.regions, masalan toshkent_shahri)."),
    FieldDefinition(name="district", required=False, type="string", description_uz="Tuman nomi."),
    FieldDefinition(name="total_amount", required=True, type="decimal",
                    description_uz="JAMI: chek satrlari summalarining yig‘indisi (QQS ichida), so‘m.",
                    example="12500.00"),
    FieldDefinition(name="discount_amount", required=False, type="decimal",
                    description_uz="Chek darajasidagi Diskont va Chegirma yig‘indisi (satr chegirmalaridan tashqari)."),
    FieldDefinition(name="vat_amount", required=False, type="decimal",
                    description_uz="Shu jumladan jami QQS (summa ichida, ustiga qo‘shilmaydi)."),
    FieldDefinition(name="cash_amount", required=False, type="decimal", description_uz="Naqd to‘lov (qaytimsiz)."),
    FieldDefinition(name="card_amount", required=False, type="decimal", description_uz="Plastik karta to‘lovi."),
    FieldDefinition(name="other_amount", required=False, type="decimal", description_uz="Boshqa to‘lov turlari."),
    FieldDefinition(name="original_fiscal_module_id", required=False, type="string",
                    description_uz="Qaytarish yoki tuzatish cheki uchun: asl chekning FM raqami."),
    FieldDefinition(name="original_receipt_number", required=False, type="string",
                    description_uz="Asl chek raqami."),
    FieldDefinition(name="original_fiscal_sign", required=False, type="string",
                    description_uz="Asl chekning fiskal belgisi."),
)  # fmt: skip

LINE_FIELDS: tuple[FieldDefinition, ...] = (
    FieldDefinition(name="line_no", required=True, type="integer", description_uz="Chekdagi satr tartib raqami."),
    FieldDefinition(name="mxik_code", required=False, type="string",
                    description_uz="MXIK (IKPU) kodi: mahsulot moslashtirish kaliti."),
    FieldDefinition(name="gtin", required=False, type="string", description_uz="Shtrix-kod (ShT kod, GTIN)."),
    FieldDefinition(name="product_name", required=True, type="string", description_uz="Chekdagi mahsulot nomi."),
    FieldDefinition(name="quantity", required=True, type="decimal", description_uz="Miqdor.", example="1.000"),
    FieldDefinition(name="unit", required=True, type="string",
                    description_uz="O‘lchov birligi, chekdagidek: dona (D.), kg, g, l, ml.", example="kg"),
    FieldDefinition(name="line_amount", required=True, type="decimal",
                    description_uz="Satr summasi (chekda bosilgan, QQS ichida). Birlik narxi = summa / miqdor."),
    FieldDefinition(name="unit_price", required=False, type="decimal",
                    description_uz="Eksport bergan birlik narxi; faqat arifmetik tekshiruv uchun."),
    FieldDefinition(name="line_discount", required=False, type="decimal", description_uz="Satr chegirmasi."),
    FieldDefinition(name="vat_rate", required=False, type="decimal",
                    description_uz="QQS stavkasi, foizda, chekda yoki eksportda berilganidek. Kod stavkani o‘zi "
                    "taxmin qilmaydi."),
    FieldDefinition(name="line_vat_amount", required=False, type="decimal",
                    description_uz="Satrdagi shu jumladan QQS summasi."),
    FieldDefinition(name="committent_tin", required=False, type="string", personal_data=True,
                    description_uz="Komitent STIRi (komissiya savdosi): kalitli taxallusga almashtiriladi."),
)  # fmt: skip

VERIFICATION_FIELDS: tuple[FieldDefinition, ...] = (
    FieldDefinition(name="fiscal_module_id", required=True, type="string", description_uz="Chek identifikatori: FM."),
    FieldDefinition(name="receipt_number", required=True, type="string", description_uz="Chek raqami."),
    FieldDefinition(name="fiscal_sign", required=True, type="string", description_uz="Fiskal belgi."),
    FieldDefinition(name="method", required=True, type="enum",
                    description_uz="authority_lookup | fiscal_sign_check"),
    FieldDefinition(name="result", required=True, type="enum",
                    description_uz="valid | invalid | not_found | error | not_available"),
    FieldDefinition(name="authority", required=False, type="string", description_uz="Tekshirgan organ."),
    FieldDefinition(name="checked_at", required=True, type="datetime", description_uz="Tekshiruv vaqti."),
)  # fmt: skip

CSV_REQUIRED = tuple(f.name for f in RECEIPT_FIELDS + LINE_FIELDS if f.required)
CSV_COLUMNS = tuple(f.name for f in RECEIPT_FIELDS + LINE_FIELDS)
TEST_FIXTURE_COLUMN = "test_fixture"  # a hand-written test fixture marks itself; it is refused outside tests

# Columns and keys that carry consumer or personal data, or cashback claims: dropped and counted, never stored.
DROPPED_PERSONAL = (
    "cashier", "cashier_name", "kassir", "buyer_phone", "phone", "phone_number", "claimant", "claimant_id",
    "consumer_id", "buyer_id", "buyer_tin", "buyer_pinfl", "pinfl", "card_number", "card_pan", "email",
)  # fmt: skip
DROPPED_CASHBACK = (
    "claim_ref",
    "claim_status",
    "claimed_at",
    "cashback_amount",
    "cashback_status",
    "claim_channel",
)

# Mapping version -> {canonical field: source column}. v1 is the canonical naming itself.
ALIASES: dict[int, dict[str, str]] = {1: {}}


def contract() -> FiscalContract:
    return FiscalContract(
        note_uz=(
            "Ichki taklif etilgan maydonlar: Soliq tomonidan tasdiqlangan API maydonlari emas. Ruxsatli eksport "
            "hali olinmagan; haqiqiy eksport kelganda uning ustun nomlari yangi xarita versiyasida shu kanonik "
            "maydonlarga bog‘lanadi. Keshbek da’volari, iste’molchi ma’lumotlari va kassir ismi import paytida "
            "tashlab yuboriladi va saqlanmaydi."
        ),
        mappings=[
            MappingVersion(
                version=ACTIVE_VERSION,
                status="active",
                formats=["csv", "jsonl"],
                record_types=["receipt", "line", "verification"],
                fields={
                    "receipt": list(RECEIPT_FIELDS),
                    "line": list(LINE_FIELDS),
                    "verification": list(VERIFICATION_FIELDS),
                },
            )
        ],
    )
