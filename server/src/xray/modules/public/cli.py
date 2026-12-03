"""`xray verify <number_id>`: prove a number of the public landing from the stored raw files.

    xray verify uzex.wq4w.149875d374         one number (ids published before still resolve)
    xray verify --all                        every number the landing shows now
    xray verify cbu.base_rate --snapshot snp_…  against a given snapshot (default: the current one)

Exit status 0 when every number is confirmed, 1 otherwise (2 for an unknown number id).
"""

from __future__ import annotations

import argparse
import json


def _run(args: argparse.Namespace) -> int:
    from xray.core.db import get_engine
    from xray.core.objectstore import LocalObjectStore
    from xray.modules.public import numbers, service
    from xray.modules.public.verify import DataReparse, verify
    from xray.settings import get_settings
    from xray.warehouse.access import context_for

    settings = get_settings()
    ctx = context_for(None, args.snapshot)
    try:
        con = ctx.duck()
        with get_engine().connect() as conn:
            if args.all:
                shown = service.highlights(conn, con, ctx.snapshot_id)
                ids = [i.number_id for i in shown.items if i.number_id]
            else:
                ids = [args.number_id]
            reader = DataReparse(conn, con, LocalObjectStore(settings.objects_dir), settings)
            reports = []
            for number_id in ids:
                number = numbers.find(con, number_id)
                if number is None:
                    print(f"{number_id}: {ctx.snapshot_id} snapshotida bunday ko‘rsatkich yo‘q")
                    return 2
                reports.append(verify(number, reader))
    finally:
        ctx.close()
    if args.json:
        print(json.dumps([{"number_id": r.number_id, "shown": r.shown, "recomputed": r.recomputed, "ok": r.ok,
                           "checks": [{"ok": c.ok, "text": c.text} for c in r.checks]} for r in reports],
                         ensure_ascii=False, indent=2))  # fmt: skip
    else:
        print(f"snapshot {ctx.snapshot_id}")
        for r in reports:
            print("\n".join(r.lines()))
    return 0 if reports and all(r.ok for r in reports) else 1


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("verify", help="recompute a landing number from the stored raw files")
    p.add_argument("number_id", nargs="?", help="e.g. cbu.base_rate (see GET /api/v1/public/highlights)")
    p.add_argument("--all", action="store_true", help="every number the landing shows now")
    p.add_argument("--snapshot", default=None, help="snapshot id (default: the current one)")
    p.add_argument("--json", action="store_true", help="machine-readable report")
    p.set_defaults(fn=lambda a: _run(a) if (a.all or a.number_id) else p.error("number_id or --all"))
