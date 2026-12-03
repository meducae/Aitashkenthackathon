"""The rules of judge mode (README decision 51), kept apart so the service, the dependencies and owner modules can
import them without a cycle. The personas, the sign-in and the reset are in judges.py.

A judge persona changes no shared state: a request with an unsafe method that needs one of READ_ONLY_FOR_JUDGES is
refused with Problem code `judge_mode` and the note JUDGE_NOTE (raised by Principal.can, so checks made inside handlers
are covered too). Reads stay open, so the administrator persona sees its screens read-only. Uploads into the shared
evidence stores are dry runs: the owner module validates the file and stores nothing (DRY_RUN_NOTE)."""

from __future__ import annotations

from xray.core.errors import Forbidden

JUDGE_PREFIX = "hakam-"  # reserved: only the personas carry it
JUDGE_NOTE = "hakam rejimi: o‘zgartirish o‘chirilgan"
DRY_RUN_NOTE = "hakam rejimi: sinov, saqlanmadi"

# Permissions whose writes change what other users see as the shared record.
READ_ONLY_FOR_JUDGES = frozenset(
    {
        "sources.manage",  # sources, files, refreshes
        "snapshots.build",  # snapshot builds and promotion
        "admin.users",  # other users' accounts and roles
        "admin.system",  # system settings
        "quarantine.review",  # data-quality decisions every engine honours
        "entities.review",  # product and enterprise identity decisions
        "ownership.manage",  # documented ownership links
        "regulatory.manage",  # the normative registry
        "fiscal.review",  # reliability decisions on fiscal records
        "signals.triage",  # the shared state of screening signals
        "screening.run",  # screening runs publish the signals everyone reads
    }
)


def is_judge(username: str | None) -> bool:
    return bool(username) and str(username).startswith(JUDGE_PREFIX)


class JudgeModeRefused(Forbidden):
    """403 `judge_mode`: the product has the feature, but a judge persona may not change shared state with it."""

    def __init__(self, permission: str | None = None) -> None:
        super().__init__(
            JUDGE_NOTE, code="judge_mode", extra={"permission": permission} if permission else None
        )
