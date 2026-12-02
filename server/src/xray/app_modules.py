"""Module registry (lead-owned). Each feature module lives in xray/modules/<name>/ and may provide:

  router.py   `router` (APIRouter, mounted under /api/v1) and optionally `admin_router`
  jobs.py     job handlers registered with @xray.modules.ops.jobs.handler(kind)

Module owners never edit this file or app.py; a module that is not present yet is skipped, so the application runs
at every stage of the build. In production a missing module is an error (see REQUIRED_IN_PROD)."""

from __future__ import annotations

import importlib
import importlib.util
import logging

from fastapi import APIRouter

log = logging.getLogger("xray.modules")

MODULES: tuple[str, ...] = (
    "iam",  # authentication, users, roles (lead)
    "ops",  # jobs, health, system status (lead)
    "sources",  # source registry, ingestion, datasets, quality, quarantine, lineage, snapshots (helper A)
    "market",  # market analytics services and REST (helper B1)
    "screening",  # statistical screening, signals, evaluation (helper B2)
    "analyst",  # AI market analyst (helper C)
    "fiscal",  # fiscal receipt integrity (wave 2)
    "investigations",  # cases, evidence, reports (wave 2)
    "network",  # relationship graphs (wave 2)
    "public",  # unauthenticated, aggregated public data for the landing page (helper F)
)
REQUIRED_IN_PROD = tuple(m for m in MODULES if m != "public")


def _exists(dotted: str) -> bool:
    try:
        return importlib.util.find_spec(dotted) is not None
    except ModuleNotFoundError:
        return False


def load_routers(env: str) -> list[APIRouter]:
    routers: list[APIRouter] = []
    for name in MODULES:
        dotted = f"xray.modules.{name}.router"
        if not _exists(dotted):
            if env == "prod" and name in REQUIRED_IN_PROD:
                raise RuntimeError(f"module {name} has no router")
            log.info("module %s not present; skipped", name)
            continue
        mod = importlib.import_module(dotted)
        for attr in ("router", "admin_router"):
            r = getattr(mod, attr, None)
            if isinstance(r, APIRouter):
                routers.append(r)
    return routers


def load_job_handlers() -> list[str]:
    loaded = []
    for name in MODULES:
        dotted = f"xray.modules.{name}.jobs"
        if _exists(dotted):
            importlib.import_module(dotted)
            loaded.append(name)
    return loaded
