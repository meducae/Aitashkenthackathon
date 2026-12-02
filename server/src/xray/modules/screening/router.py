"""Mounts both screening sub-routers (lead-owned glue; owners edit only their sub-package)."""

from fastapi import APIRouter

from xray.modules.screening.signals.router import router as signals_router
from xray.modules.screening.stats.router import router as stats_router

router = APIRouter(tags=["screening"])
router.include_router(stats_router)
router.include_router(signals_router)
