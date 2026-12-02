"""Background jobs: source.ingest_file, source.refresh (live fetch, only with XRAY_ALLOW_NETWORK_SOURCES) and
snapshot.build."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from xray.core.objectstore import LocalObjectStore
from xray.modules.ops.jobs import JobContext, handler
from xray.modules.sources import ingest
from xray.settings import get_settings


@handler("source.ingest_file")
def ingest_file_job(ctx: JobContext) -> dict[str, Any]:
    file_id = UUID(str(ctx.payload["file_id"]))
    mode = str(ctx.payload.get("mode", "full"))
    with ctx.engine.begin() as conn:
        return ingest.ingest_file(
            conn,
            LocalObjectStore(get_settings().objects_dir),
            file_id,
            mode=mode,
            job_id=ctx.job_id,
            triggered_by=ctx.created_by,
        )


@handler("snapshot.build")
def snapshot_build_job(ctx: JobContext) -> dict[str, Any]:
    from xray.warehouse.build import build_snapshot

    result = build_snapshot(
        ctx.engine,
        created_by=ctx.created_by,
        job_id=ctx.job_id,
        promote=bool(ctx.payload.get("promote", True)),
        progress=lambda step: ctx.progress(step=step),
    )
    return {
        "snapshot_id": result.snapshot_id,
        "bytes": result.bytes,
        "seconds": result.seconds,
        "datasets": result.datasets,
        "tables": result.tables,
    }


@handler("source.refresh")
def refresh_job(ctx: JobContext) -> dict[str, Any]:
    from xray.modules.sources import fetch

    return fetch.refresh(
        ctx.engine,
        str(ctx.payload["source_id"]),
        job_id=ctx.job_id,
        triggered_by=ctx.created_by,
        progress=ctx.progress,
        check_cancelled=ctx.check_cancelled,
    )


@handler("source.daily")
def daily_job(ctx: JobContext) -> dict[str, Any]:
    """The daily collector (fetch.daily). Queued by `xray sources daily`; the application never schedules it itself."""
    from xray.modules.sources import fetch

    return fetch.daily(
        ctx.engine,
        job_id=ctx.job_id,
        triggered_by=ctx.created_by,
        progress=ctx.progress,
        check_cancelled=ctx.check_cancelled,
    )
