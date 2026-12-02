"""`xray sources ...`, `xray snapshot ...` and `xray data ...` commands.

sources seed               load the stored regulatory copies (registries, the 716 requirement, the CBU base rate), write
                           the source catalogue and schema mappings, register and ingest the committed reference files
                           and, when XRAY_REGISTRY_DIR is set, the organizer registry in place (never copied)
sources list               sources with their latest run, files and freshness
sources ingest PATH        register and ingest one file (--source, optional --data-class for price observation CSVs)
snapshot build [--wait]    enqueue snapshot.build, or with --wait build in this process and print time, size and rows
snapshot list              registered snapshots
data report                write docs/data/INVENTORY.md and docs/data/QUALITY.md from the current snapshot
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _store() -> Any:
    from xray.core.objectstore import LocalObjectStore
    from xray.settings import get_settings

    return LocalObjectStore(get_settings().objects_dir)


def _seed(args: argparse.Namespace) -> int:
    from xray.core.db import transaction
    from xray.modules.regulatory.cli import load_reference
    from xray.modules.sources import ingest

    regulatory = load_reference()
    print(
        "regulatory: "
        + json.dumps(
            {k: regulatory.get(k) for k in ("new_versions", "entries", "reference_rate_rows")}, default=str
        )
    )
    with transaction() as conn:
        out = ingest.seed(conn, _store())
    print(f"sources: {out['sources']}, new schema mappings: {out['new_mappings']}")
    for f in out["files"]:
        print(f"  {f['source']}: {f['file']} {'registered' if f['new'] else 'already registered'}")
    return 0


def _list(_: argparse.Namespace) -> int:
    from sqlalchemy import func, select

    from xray.core.db import transaction
    from xray.db.schema import src
    from xray.modules.sources import ingest, service
    from xray.settings import get_settings

    with transaction() as conn:
        latest = ingest.latest_run_by_source(conn)
        counts: dict[str, int] = {
            r[0]: r[1]
            for r in conn.execute(
                select(src.source_files.c.source_id, func.count())
                .where(src.source_files.c.status == "ingested")
                .group_by(src.source_files.c.source_id)
            )
        }
        for row in conn.execute(select(src.sources).order_by(src.sources.c.id)):
            run = latest.get(row.id)
            last = (
                f"{run.status} {run.finished_at:%Y-%m-%d %H:%M}"
                if run is not None and run.finished_at
                else "-"
            )
            state, _note = service.integration(
                row.id, row.integration_state, row.integration_note, get_settings().allow_network_sources, run
            )
            print(f"{row.id:<24} {row.provenance:<24} {state:<16} files {counts.get(row.id, 0):>3}  {last}")
    return 0


def _refresh(args: argparse.Namespace) -> int:
    import json

    from xray.core.db import get_engine, transaction
    from xray.core.errors import ApiError
    from xray.modules.ops import jobs
    from xray.modules.sources import fetch

    try:
        fetch.check_refreshable(args.source_id)
    except ApiError as exc:
        print(f"{exc.code}: {exc.detail}")
        return 2
    if args.wait:
        print(
            json.dumps(fetch.refresh(get_engine(), args.source_id), ensure_ascii=False, indent=2, default=str)
        )
        return 0
    with transaction() as conn:
        job_id = jobs.enqueue(conn, "source.refresh", {"source_id": args.source_id})
    print(f"queued source.refresh {job_id} (run `xray worker` to process it)")
    return 0


def _daily(args: argparse.Namespace) -> int:
    from xray.core.db import get_engine, transaction
    from xray.core.timeutil import tashkent_today
    from xray.modules.ops import jobs
    from xray.modules.sources import fetch
    from xray.settings import get_settings

    if not get_settings().allow_network_sources:
        print("network_disabled: XRAY_ALLOW_NETWORK_SOURCES=false")
        return 2
    if args.wait:
        print(json.dumps(fetch.daily(get_engine()), ensure_ascii=False, indent=2, default=str))
        return 0
    from sqlalchemy import select, text

    from xray.db.schema import ops

    with (
        transaction() as conn
    ):  # one collector queued or running at a time; a failed or cancelled one can be re-queued
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtext('xray.source.daily'))"))
        active = conn.execute(
            select(ops.jobs.c.id, ops.jobs.c.status).where(
                ops.jobs.c.kind == "source.daily", ops.jobs.c.status.in_(("queued", "running"))
            )
        ).first()
        if active is not None:
            print(f"source.daily {active.id} is already {active.status}")
            return 0
        job_id = jobs.enqueue(conn, "source.daily", {"queued_on": tashkent_today().isoformat()})
    print(f"queued source.daily {job_id} (run `xray worker` to process it)")
    return 0


def _ingest(args: argparse.Namespace) -> int:
    from xray.core.db import transaction
    from xray.modules.sources import ingest

    path = Path(args.path)
    with transaction() as conn:
        row, created = ingest.register_file(
            conn,
            _store(),
            args.source,
            data=path.read_bytes(),
            original_name=path.name,
            origin="upload",
            data_class=args.data_class,
        )
        out = (
            ingest.ingest_file(conn, _store(), row.id)
            if created or row.status == "received"
            else ingest.record_duplicate_attempt(conn, row)
        )
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return 0 if out["status"] != "failed" else 1


def print_build(result: Any) -> None:
    print(
        f"snapshot {result.snapshot_id}: {result.seconds:.1f} s, {result.bytes / 1e6:.1f} MB, {result.path}"
    )
    for d in result.datasets:
        print(
            f"  dataset {d['dataset_id']:<24} {d['class']:<24} rows {d['rows']:>9}  calendar {d['calendar_id']}"
        )
    for table, n in result.tables.items():
        print(f"  {table:<34} {n:>10}")
    rec = result.stats.get("registry", {}).get("reconciliation")
    if rec:
        print("  registry reconciliation: " + json.dumps(rec, ensure_ascii=False))


def _build(args: argparse.Namespace) -> int:
    from xray.core.db import get_engine, transaction
    from xray.modules.ops import jobs

    if not args.wait:
        with transaction() as conn:
            job_id = jobs.enqueue(conn, "snapshot.build", {"promote": not args.no_promote})
        print(f"queued snapshot.build job {job_id} (run `xray worker`)")
        return 0
    from xray.warehouse.build import build_snapshot

    result = build_snapshot(
        get_engine(), promote=not args.no_promote, progress=lambda s: print(f"  … {s}", flush=True)
    )
    print_build(result)
    return 0


def _snapshots(_: argparse.Namespace) -> int:
    from sqlalchemy import select

    from xray.core.db import transaction
    from xray.db.schema import ana

    with transaction() as conn:
        for r in conn.execute(select(ana.snapshots).order_by(ana.snapshots.c.created_at.desc()).limit(20)):
            mark = "*" if r.is_current else " "
            print(
                f"{mark} {r.id} {r.status:<8} {(r.bytes or 0) / 1e6:8.1f} MB  {r.created_at:%Y-%m-%d %H:%M}"
            )
    return 0


def _report(args: argparse.Namespace) -> int:
    from xray.modules.sources.report import write_reports

    path = None
    if args.snapshot:
        from sqlalchemy import select

        from xray.core.db import transaction
        from xray.db.schema import ana

        with transaction() as conn:
            path = conn.execute(
                select(ana.snapshots.c.path).where(
                    ana.snapshots.c.id == args.snapshot, ana.snapshots.c.status == "ready"
                )
            ).scalar()
        if path is None:
            raise SystemExit(f"snapshot {args.snapshot} is not a ready snapshot")
    for written in write_reports(Path(args.out) if args.out else None, path):
        print(f"wrote {written}")
    return 0


def register(sub: Any) -> None:
    sources = sub.add_parser("sources", help="data sources: seed, list, ingest")
    s = sources.add_subparsers(dest="sources_cmd", required=True)
    s.add_parser("seed").set_defaults(fn=_seed)
    s.add_parser("list").set_defaults(fn=_list)
    p = s.add_parser("refresh", help="live fetch of a public source (needs XRAY_ALLOW_NETWORK_SOURCES=true)")
    p.add_argument("source_id")
    p.add_argument("--wait", action="store_true", help="fetch in this process and print the run")
    p.set_defaults(fn=_refresh)
    p = s.add_parser(
        "daily",
        help="daily collector: CBU, uzex.uz listing/register by cadence, monitoring, weekly quotes "
        "(needs XRAY_ALLOW_NETWORK_SOURCES=true; not scheduled by the application)",
    )
    p.add_argument("--wait", action="store_true", help="collect in this process and print the result")
    p.set_defaults(fn=_daily)
    p = s.add_parser("ingest")
    p.add_argument("path")
    p.add_argument("--source", required=True)
    p.add_argument("--data-class", dest="data_class")
    p.set_defaults(fn=_ingest)

    snapshot = sub.add_parser("snapshot", help="analytical snapshots: build, list")
    sn = snapshot.add_subparsers(dest="snapshot_cmd", required=True)
    p = sn.add_parser("build")
    p.add_argument("--wait", action="store_true", help="build in this process and report time, size and rows")
    p.add_argument(
        "--no-promote", action="store_true", help="register the snapshot without making it current"
    )
    p.set_defaults(fn=_build)
    sn.add_parser("list").set_defaults(fn=_snapshots)

    data = sub.add_parser("data", help="data inventory and quality reports")
    d = data.add_subparsers(dest="data_cmd", required=True)
    p = d.add_parser("report")
    p.add_argument("--out", help="directory (default docs/data)")
    p.add_argument("--snapshot", help="a ready snapshot id instead of the current one")
    p.set_defaults(fn=_report)
