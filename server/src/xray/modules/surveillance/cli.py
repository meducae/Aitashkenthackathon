"""`uv run xray surveillance seed-rules | run [--dataset <id>]... [--wait] [--timeout <s>]`.

`run` queues a `surveillance.run` job for each named dataset, or one job for every daily dataset of the current
snapshot when no dataset is named. A request already covered by a queued or running job reuses that job.
With --wait the command also processes queued surveillance jobs in this process (so the demo needs no separate
worker), follows any that a worker is running, and prints each job's result: the snapshot, the rule versions and one
stored run per dataset with its counts. Exit status: 0 all succeeded, 1 a job failed or was cancelled, 2 invalid
request or timeout."""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any
from uuid import UUID

TERMINAL = ("succeeded", "failed", "cancelled")


def _seed(_: argparse.Namespace) -> int:
    from xray.core.db import get_engine
    from xray.modules.surveillance.rules import seed_default_rules

    with get_engine().begin() as conn:
        inserted = seed_default_rules(conn)
    print(f"monitoring rules seeded: {inserted} new")
    return 0


def _queue(args: argparse.Namespace) -> list[dict[str, Any]]:
    from xray.core.db import get_engine
    from xray.modules.surveillance.runner import check_dataset, enqueue_run
    from xray.warehouse.access import context_for

    ctx = context_for(None)
    try:
        con = ctx.duck()
        for dataset_id in args.dataset or []:
            check_dataset(con, dataset_id)  # 422 before anything is queued
        snapshot_id = ctx.snapshot_id
    finally:
        ctx.close()
    targets: list[str | None] = list(dict.fromkeys(args.dataset)) if args.dataset else [None]
    queued = []
    with get_engine().begin() as conn:
        for dataset_id in targets:
            job_id, status, created = enqueue_run(conn, dataset_id, created_by=None)
            queued.append(
                {
                    "job_id": str(job_id),
                    "dataset_id": dataset_id or "all_daily",
                    "status": status,
                    "reused": not created,
                    "snapshot_id": snapshot_id,
                }
            )
    return queued


def _wait(job_ids: list[UUID], timeout: float) -> tuple[list[dict[str, Any]], bool]:
    """Process queued surveillance jobs here until every job in job_ids is terminal; (final rows, timed out)."""
    import xray.modules.surveillance.jobs  # noqa: F401  (registers the handler in this process)
    from xray.core.db import get_engine
    from xray.modules.ops import jobs
    from xray.modules.surveillance.store import JOB_KIND

    engine = get_engine()
    deadline = time.monotonic() + timeout
    shown: dict[UUID, Any] = {}
    while True:
        with engine.connect() as conn:
            rows = [jobs.get(conn, j) for j in job_ids]
        for row in rows:
            if row["status"] not in TERMINAL and row["progress"] and row["progress"] != shown.get(row["id"]):
                shown[row["id"]] = row["progress"]
                print(f"[{row['id']}] {json.dumps(row['progress'], ensure_ascii=False)}", file=sys.stderr)
        if all(r["status"] in TERMINAL for r in rows):
            return rows, False
        if time.monotonic() > deadline:
            return rows, True
        claimed = jobs.claim(engine, [JOB_KIND])
        if claimed is not None:
            print(f"[{claimed['id']}] running here: {json.dumps(claimed['payload'])}", file=sys.stderr)
            jobs.run_one(engine, claimed)
        else:
            time.sleep(0.5)  # a worker is running it, or it waits for its run_after


def _run(args: argparse.Namespace) -> int:
    from xray.core.errors import ServiceUnavailable, UnprocessableData

    try:
        queued = _queue(args)
    except (
        UnprocessableData,
        ServiceUnavailable,
    ) as exc:  # unknown dataset, no daily rows, or no current snapshot
        print(f"error: {exc.code}: {exc}", file=sys.stderr)
        return 2
    if not args.wait:
        print(json.dumps({"jobs": queued, "next": "uv run xray worker, or repeat with --wait"}, indent=1))
        return 0
    rows, timed_out = _wait([UUID(q["job_id"]) for q in queued], args.timeout)
    out = [
        {
            "job_id": str(r["id"]),
            "dataset_id": q["dataset_id"],
            "status": r["status"],
            "result": r["result"],
            "error": r["error"],
        }
        for q, r in zip(queued, rows, strict=True)
    ]
    print(json.dumps({"jobs": out}, ensure_ascii=False, indent=1, default=str))
    if timed_out:
        print(f"error: not finished after {args.timeout:g} s", file=sys.stderr)
        return 2
    return 0 if all(r["status"] == "succeeded" for r in rows) else 1


def register(sub: Any) -> None:
    p = sub.add_parser("surveillance", help="daily surveillance: rules and runs")
    s = p.add_subparsers(dest="surveillance_command", required=True)
    s.add_parser("seed-rules", help="insert the default monitoring rule versions").set_defaults(fn=_seed)
    r = s.add_parser(
        "run",
        help="queue episodes and signals of a dataset (or of every daily dataset) on the current snapshot",
    )
    r.add_argument(
        "--dataset", action="append", help="dataset id; repeat for several; omit for every daily dataset"
    )
    r.add_argument("--wait", action="store_true", help="process the job here and print the stored runs")
    r.add_argument("--timeout", type=float, default=1800.0, help="seconds to wait with --wait (default 1800)")
    r.set_defaults(fn=_run)
