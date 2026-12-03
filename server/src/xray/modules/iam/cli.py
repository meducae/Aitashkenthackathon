"""`xray judges reset` (README decision 51): revoke the judge personas' sessions, delete their data through the owners'
cleaners, re-seed the personas, and print what still refers to them. The audit log is never touched."""

from __future__ import annotations

import argparse
from typing import Any


def _reset(_: argparse.Namespace) -> int:
    from xray.core.db import get_engine
    from xray.modules.iam import judges

    with get_engine().begin() as conn:
        report = judges.reset(conn)
    print(f"personas: {', '.join(f'{u} ({r})' for r, u in report.personas.items())}")
    print(f"sessions revoked: {report.sessions_revoked}")
    for owner, covers, rows in report.cleaned:
        print(f"deleted by {owner}: {rows} ({covers})")
    for owner, error in report.failed:
        print(f"FAILED cleaner of {owner}: {error}")
    if not judges.CLEANERS:
        print("no owner has registered a cleaner yet")
    for column, rows in report.remaining:
        print(f"still referring to a persona: {column} = {rows} rows (no cleaner covers it)")
    return 1 if report.failed else 0


def register(sub: Any) -> None:
    p = sub.add_parser("judges", help="judge personas (decision 51)")
    judges_sub = p.add_subparsers(dest="judges_command", required=True)
    r = judges_sub.add_parser("reset", help="revoke sessions, delete the personas' data, re-seed them")
    r.set_defaults(fn=_reset)
