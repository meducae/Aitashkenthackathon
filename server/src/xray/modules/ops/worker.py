"""Worker process: `xray worker`. Polls the queue (and wakes early on NOTIFY), recovers stale jobs, runs handlers.
Stops cleanly on SIGTERM/SIGINT after the current job."""

from __future__ import annotations

import logging
import select as _select
import signal
import time

import psycopg

from xray.core.db import get_engine
from xray.core.logging import log_event
from xray.modules.ops import jobs
from xray.settings import get_settings

log = logging.getLogger("xray.worker")


def _listen_conn() -> psycopg.Connection | None:
    url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")
    try:
        conn = psycopg.connect(url, autocommit=True)
        conn.execute("LISTEN xray_jobs")
        return conn
    except Exception:  # pragma: no cover - polling still works without NOTIFY
        log.warning("LISTEN unavailable; polling only")
        return None


def run_worker(poll_seconds: float = 2.0, once: bool = False) -> None:
    from xray.app_modules import load_job_handlers

    load_job_handlers()
    engine = get_engine()
    stop = False

    def _stop(*_: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    listener = _listen_conn()
    log_event(log, logging.INFO, "worker.started", worker=jobs.WORKER_ID, kinds=jobs.registered_kinds())
    last_recover = 0.0
    while not stop:
        if time.monotonic() - last_recover > 60:
            recovered = jobs.recover_stale(engine)
            if recovered:
                log_event(log, logging.WARNING, "worker.recovered_stale", count=recovered)
            last_recover = time.monotonic()
        row = jobs.claim(engine)
        if row is not None:
            jobs.run_one(engine, row)
            continue
        if once:
            break
        if listener is not None:
            _select.select([listener.fileno()], [], [], poll_seconds)
            for _ in listener.notifies(timeout=0):
                pass
        else:
            time.sleep(poll_seconds)
    log_event(log, logging.INFO, "worker.stopped", worker=jobs.WORKER_ID)
