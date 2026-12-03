"""`xray intl seed`: load the benchmark's reference records (VAT rates, PPP factors, approved matches) into the
operational schema. Idempotent; an analyst's match decision is never re-decided."""

from __future__ import annotations

import argparse
import json
from typing import Any


def _seed(_: argparse.Namespace) -> int:
    from pathlib import Path

    from xray.core.db import get_engine
    from xray.modules.intl import seed
    from xray.settings import get_settings

    with get_engine().begin() as conn:
        report = seed.seed(conn, Path(get_settings().reference_dir))
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=1, default=str))
    return 0


def register(sub: Any) -> None:
    p = sub.add_parser("intl", help="international price benchmarks")
    intl_sub = p.add_subparsers(dest="intl_command", required=True)
    intl_sub.add_parser("seed", help="load the reference records (idempotent)").set_defaults(fn=_seed)
