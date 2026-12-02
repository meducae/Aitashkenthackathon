"""`uv run xray surveillance seed-rules | run --dataset <id>`."""

from __future__ import annotations

import argparse
import json
from typing import Any


def _seed(_: argparse.Namespace) -> int:
    from xray.core.db import get_engine
    from xray.modules.surveillance.rules import seed_default_rules

    with get_engine().begin() as conn:
        inserted = seed_default_rules(conn)
    print(f"monitoring rules seeded: {inserted} new")
    return 0


def _run(args: argparse.Namespace) -> int:
    from xray.core.db import get_engine
    from xray.modules.surveillance.runner import run_dataset

    result = run_dataset(get_engine(), args.dataset)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


def register(sub: Any) -> None:
    p = sub.add_parser("surveillance", help="daily surveillance: rules and runs")
    s = p.add_subparsers(dest="surveillance_command", required=True)
    s.add_parser("seed-rules", help="insert the default monitoring rule versions").set_defaults(fn=_seed)
    r = s.add_parser("run", help="compute episodes and signals of a dataset on the current snapshot")
    r.add_argument("--dataset", required=True)
    r.set_defaults(fn=_run)
