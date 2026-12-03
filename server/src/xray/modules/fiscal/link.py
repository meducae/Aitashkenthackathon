"""The QR link of a fiscal receipt (path b). Parsed, validated and stored as evidence; never fetched by the server.

The parameters are the ones the official page itself reads (ofd.soliq.uz SPA bundle, checked 2026-12-02): `t` the
terminal / fiscal module id, `r` the receipt number, `c` the payment date, `s` the fiscal sign and, on some links, `h` a
fiscal-sign hash. `/check` is a cash-register receipt, `/epi` an electronic payment receipt. The format of `c` is not
documented; a 14-digit value is read as YYYYMMDDHHMMSS in Tashkent time and shown for the analyst to confirm, any other
value is kept verbatim and the analyst enters the time from the receipt.

Only links an analyst submits are parsed. Nothing here enumerates, guesses or completes receipt numbers or signs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

from xray.core.errors import UnprocessableData
from xray.core.timeutil import TASHKENT

HOSTS = ("ofd.soliq.uz",)
KINDS = {"/check": "check", "/epi": "epi"}
TOKEN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
STAMP = re.compile(r"^\d{14}$")
MAX_URL = 600


@dataclass(frozen=True)
class ReceiptLink:
    url: str  # normalised: https, host, path and the known parameters only
    host: str
    kind: str  # check | epi
    terminal_id: str
    receipt_number: str
    issued_raw: str
    issued_at: datetime | None
    fiscal_sign: str | None
    fiscal_sign_hash: str | None


def _bad(message: str) -> UnprocessableData:
    return UnprocessableData(message, code="receipt_link_invalid")


def parse_link(text: str) -> ReceiptLink:
    raw = text.strip()
    if not raw or len(raw) > MAX_URL:
        raise _bad("Chek havolasi bo‘sh yoki juda uzun.")
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError as exc:  # a malformed host or port
        raise _bad("Havola o‘qilmadi.") from exc
    if parts.scheme not in ("https", "http"):
        raise _bad("Havola https:// bilan boshlanishi kerak.")
    host = (parts.hostname or "").lower()
    if host not in HOSTS or parts.username or parts.password or port not in (None, 443):
        raise _bad("Faqat rasmiy chek sahifasi havolasi qabul qilinadi: https://ofd.soliq.uz/check?…")
    path = parts.path.rstrip("/") or "/"
    kind = KINDS.get(path)
    if kind is None:
        raise _bad("Havola /check yoki /epi sahifasiga olib borishi kerak.")
    query = parse_qs(parts.query, keep_blank_values=False)
    values: dict[str, str] = {}
    for name in ("t", "r", "c", "s", "h"):
        got = query.get(name, [])
        if len(got) > 1:
            raise _bad(f"`{name}` parametri bir necha marta berilgan.")
        if got:
            if not TOKEN.match(got[0]):
                raise _bad(f"`{name}` parametrida ruxsat etilmagan belgilar bor.")
            values[name] = got[0]
    missing = [n for n in ("t", "r", "c") if n not in values]
    if missing:
        raise _bad("Havolada majburiy parametrlar yo‘q: " + ", ".join(missing) + ".")
    issued_at = None
    if STAMP.match(values["c"]):
        try:
            issued_at = datetime.strptime(values["c"], "%Y%m%d%H%M%S").replace(tzinfo=TASHKENT)
        except ValueError:
            issued_at = None
    query_out = "&".join(f"{n}={values[n]}" for n in ("t", "r", "c", "s", "h") if n in values)
    return ReceiptLink(
        url=f"https://{host}{path}?{query_out}",
        host=host,
        kind=kind,
        terminal_id=values["t"],
        receipt_number=values["r"],
        issued_raw=values["c"],
        issued_at=issued_at,
        fiscal_sign=values.get("s"),
        fiscal_sign_hash=values.get("h"),
    )
