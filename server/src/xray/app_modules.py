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
    "regulatory",  # regulatory product registries from lex.uz (session: surveillance)
    "sources",  # source registry, ingestion, datasets, quality, quarantine, lineage, snapshots (session: data)
    "observations",  # read access to observed series and economic factors (session: data)
    "surveillance",  # daily surveillance: matrix, episodes, monitoring signals (session: surveillance)
    "market",  # market analytics services and REST (synthetic evaluation mode)
    "screening",  # statistical screening and cartel detectors (stats/, signals/)
    "market_dna",  # Market DNA profiles and parameters (session: dna)
    "explanation",  # price explanation and district-level local markets (session: dna)
    "simulation",  # market digital twin, calibration, detector evaluation, consumer impact (session: simulation)
    "analyst",  # AI market analyst
    "investigations",  # cases, evidence, reports
    "hypotheses",  # investigation hypothesis engine: events, runs, evidence graph (session: hypotheses)
    "fiscal",  # fiscal receipt integrity (awaiting authorized data)
    "intl",  # international price benchmarks (session: intl)
    "retail",  # retail shelf prices: export upload, identity review, analytics (session: fiscal)
    "network",  # relationship graphs
    "public",  # unauthenticated, aggregated public data for the landing page
)
# Planned modules without code yet. They stay in MODULES, so their routers load the day they exist, but production
# does not wait for them: market analytics are served by observations, screening and market_dna today, and network
# intelligence is assigned and not built. Every other module, the public landing API included, must be present.
PLANNED = ("market", "network")
REQUIRED_IN_PROD = tuple(m for m in MODULES if m not in PLANNED)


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
