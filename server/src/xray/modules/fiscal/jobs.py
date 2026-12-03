"""Background jobs: fiscal.import (one authorized export file) and fiscal.reprocess (re-run the integrity rules over
both sources after mapping changes or review decisions)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from xray.core.objectstore import LocalObjectStore
from xray.modules.fiscal import paths, store
from xray.modules.ops.jobs import JobContext, handler
from xray.settings import get_settings


@handler("fiscal.import")
def import_job(ctx: JobContext) -> dict[str, Any]:
    with ctx.engine.begin() as conn:
        return paths.import_export(
            conn,
            LocalObjectStore(get_settings().objects_dir),
            UUID(str(ctx.payload["file_id"])),
            mode=str(ctx.payload.get("mode", "incremental")),
            triggered_by=ctx.created_by,
            job_id=ctx.job_id,
        )


@handler("fiscal.reprocess")
def reprocess_job(ctx: JobContext) -> dict[str, Any]:
    out: dict[str, Any] = {}
    with ctx.engine.begin() as conn:
        for source_id in store.SOURCES:
            out[source_id] = store.evaluate_source(conn, source_id)
    return out
