"""Permissions as code. Every route and analyst tool declares one permission from this registry; roles map to
permissions here and are mirrored into iam.role_permissions at startup (`sync_roles`). Resource-level rules (for
example case membership) are enforced in the owning service, on top of these checks."""

from __future__ import annotations

from dataclasses import dataclass

PERMISSIONS: dict[str, str] = {
    "market.read": "Bozor tahlillari va kuzatuvlarini ko‘rish",
    "market.export": "Kuzatuv va tahlil natijalarini eksport qilish",
    "signals.read": "Skrining signallari va sinxronlik tahlilini ko‘rish",
    "signals.triage": "Signal holatini o‘zgartirish",
    "screening.run": "Skrining hisobini ishga tushirish",
    "cases.read": "A’zo bo‘lgan tekshiruvlarni ko‘rish",
    "cases.read_all": "Barcha tekshiruvlarni ko‘rish",
    "cases.create": "Tekshiruv ochish",
    "cases.edit": "Tekshiruvga izoh, dalil va muqobil izoh qo‘shish",
    "cases.assign": "Tekshiruvga a’zo tayinlash",
    "cases.decide": "Tekshiruv holatini yakuniy o‘zgartirish (yopish, yuqoriga uzatish)",
    "cases.export": "Tekshiruv hisoboti va dalillar to‘plamini yuklab olish",
    "fiscal.read": "Fiskal cheklar (taxallusli) va yaxlitlik signallarini ko‘rish",
    "fiscal.review": "Fiskal yozuvlar bo‘yicha ishonchlilik qarori",
    "fiscal.import": "Ruxsat etilgan fiskal eksportni yuklash",
    "fiscal.submit": "Ochiq chek havolasini va chekdan qo‘lda kiritilgan satrlarni yuborish",
    "observations.submit": "Xodim kuzatuvlarini (CSV v1) yuklash",
    "sources.read": "Manbalar, yuklamalar va sifat hisobotlarini ko‘rish",
    "sources.manage": "Manbalarni boshqarish, fayl yuklash va yangilash",
    "snapshots.build": "Tahliliy snapshot qurish",
    "quarantine.review": "Karantindagi yozuvlar bo‘yicha qaror",
    "entities.review": "Mahsulot va korxona moslashtirishni tasdiqlash",
    "ownership.manage": "Hujjatlangan egalik aloqalarini kiritish",
    "ai.use": "AI tahlilchidan foydalanish",
    "simulation.run": "Bozor simulyatsiyasi, kalibrlash va detektor baholashini ishga tushirish",
    "regulatory.manage": "Normativ reyestr hujjatlarini yangilash va mahsulot moslashtirishni tasdiqlash",
    "admin.users": "Foydalanuvchilar va rollarni boshqarish",
    "admin.audit": "Audit jurnalini ko‘rish",
    "admin.system": "Tizim holati va sozlamalarini ko‘rish",
}


@dataclass(frozen=True)
class Role:
    code: str
    name: str
    description: str
    permissions: frozenset[str]


_ANALYST = frozenset(
    {
        "market.read",
        "market.export",
        "signals.read",
        "signals.triage",
        "cases.read",
        "cases.create",
        "cases.edit",
        "fiscal.read",  # the receipt sample analysts submit (merchants as keyed codes only)
        "fiscal.submit",
        "observations.submit",  # their own CSV v1 observations (directive 06 frame 4)
        "sources.read",
        "ai.use",
        "simulation.run",
    }
)

ROLES: dict[str, Role] = {
    r.code: r
    for r in (
        Role(
            "admin",
            "Administrator",
            "Foydalanuvchilar, rollar, audit va tizim holati. Tahliliy ma’lumotni faqat o‘qiydi.",
            frozenset({"admin.users", "admin.audit", "admin.system", "sources.read", "market.read"}),
        ),
        Role("analyst", "Tahlilchi", "Bozor tahlili, signallar, AI tahlilchi va tekshiruv ochish.", _ANALYST),
        Role(
            "investigator",
            "Tergovchi",
            "Tahlilchi huquqlari, tayinlash, eksport va fiskal ma’lumotni o‘qish.",
            _ANALYST | {"cases.assign", "cases.export", "fiscal.read"},
        ),
        Role(
            "reviewer",
            "Nazoratchi",
            "Barcha tekshiruvlarni ko‘radi, yakuniy qaror va fiskal ishonchlilik qarori.",
            frozenset(
                {
                    "market.read",
                    "signals.read",
                    "cases.read",
                    "cases.read_all",
                    "cases.edit",
                    "cases.decide",
                    "cases.export",
                    "fiscal.read",
                    "fiscal.review",
                    "sources.read",
                    "ai.use",
                }
            ),
        ),
        Role(
            "data_operator",
            "Ma’lumot operatori",
            "Manbalar, yuklamalar, karantin, snapshot va skrining hisoblari.",
            frozenset(
                {
                    "market.read",
                    "sources.read",
                    "sources.manage",
                    "snapshots.build",
                    "screening.run",
                    "quarantine.review",
                    "entities.review",
                    "ownership.manage",
                    "fiscal.import",
                    "signals.read",
                    "regulatory.manage",
                    "simulation.run",
                }
            ),
        ),
        Role(
            "auditor",
            "Auditor",
            "Audit jurnali va barcha tekshiruvlarni faqat o‘qish.",
            frozenset(
                {"admin.audit", "cases.read", "cases.read_all", "market.read", "signals.read", "sources.read"}
            ),
        ),
    )
}

for _role in ROLES.values():
    unknown = _role.permissions - PERMISSIONS.keys()
    if unknown:  # pragma: no cover - import-time guard
        raise RuntimeError(f"role {_role.code} references unknown permissions {sorted(unknown)}")


def permissions_for(role_codes: list[str] | tuple[str, ...] | set[str]) -> frozenset[str]:
    perms: set[str] = set()
    for code in role_codes:
        role = ROLES.get(code)
        if role is not None:
            perms |= role.permissions
    return frozenset(perms)
