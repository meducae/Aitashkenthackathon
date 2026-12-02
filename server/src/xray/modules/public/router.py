"""/public: anonymous, rate-limited read API for the landing page (contract: xray/contracts/public.py).

No route here authenticates or reads the session: they return observed-class aggregates of the current snapshot
(and, in the teaser, a labelled simulation result). Results are cached per snapshot id; the per-IP limit applies to
every route before any work is done."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import Connection

from xray.contracts.public import PublicHighlights, PublicRegistryCoverage, PublicSimulationTeaser
from xray.core.db import DB
from xray.core.errors import TooManyRequests
from xray.modules.iam.deps import client_ip
from xray.modules.public import service
from xray.modules.public.limits import RateLimiter, SnapshotCache
from xray.warehouse.access import AnalyticsContextImpl, context_for

RATE_LIMIT = 60  # requests per client IP per window, all public routes together (a page load makes three)
RATE_WINDOW_SECONDS = 60.0
CACHE_CONTROL = "public, max-age=60"

limiter = RateLimiter(RATE_LIMIT, RATE_WINDOW_SECONDS)
cache = SnapshotCache()


def rate_limited(request: Request) -> None:
    retry_after = limiter.hit(client_ip(request) or "unknown")
    if retry_after is not None:
        raise TooManyRequests(
            "Juda ko‘p so‘rov. Birozdan keyin qayta urinib ko‘ring.", extra={"retry_after": retry_after}
        )


def snapshot() -> Iterator[AnalyticsContextImpl]:
    """The current snapshot, anonymously (no principal): 503 problem `no_snapshot` when none is ready."""
    ctx = context_for(None)
    try:
        yield ctx
    finally:
        ctx.close()


router = APIRouter(prefix="/public", tags=["public"], dependencies=[Depends(rate_limited)])


@router.get(
    "/highlights",
    response_model=PublicHighlights,
    summary="Kuzatilgan ma’lumotlar: bosh sahifa ko‘rsatkichlari",
)
def get_highlights(response: Response, ctx: AnalyticsContextImpl = Depends(snapshot)) -> PublicHighlights:
    response.headers["Cache-Control"] = CACHE_CONTROL
    return cache.get_or_compute(
        ("highlights", ctx.snapshot_id), lambda: service.highlights(ctx.duck(), ctx.snapshot_id)
    )


@router.get(
    "/registry-coverage",
    response_model=PublicRegistryCoverage,
    summary="Ijtimoiy ahamiyatga ega mahsulotlar (VMQ-716, 1-ilova) va ularning kuzatuv qamrovi",
)
def get_registry_coverage(
    response: Response, ctx: AnalyticsContextImpl = Depends(snapshot), conn: Connection = DB
) -> PublicRegistryCoverage:
    response.headers["Cache-Control"] = CACHE_CONTROL
    return cache.get_or_compute(
        ("registry_coverage", ctx.snapshot_id),
        lambda: service.registry_coverage(conn, ctx.duck(), ctx.snapshot_id),
    )


@router.get(
    "/simulation-teaser",
    response_model=PublicSimulationTeaser,
    responses={204: {"description": "Kalibrlangan simulyatsiya hisobi hali yo‘q"}},
    summary="Simulyatsiya natijasi (kuzatuv emas): oxirgi kalibrlangan hisob",
)
def get_simulation_teaser(
    response: Response, ctx: AnalyticsContextImpl = Depends(snapshot), conn: Connection = DB
) -> PublicSimulationTeaser | Response:
    run = service.latest_calibrated_run(conn)
    teaser = (
        cache.get_or_compute(
            ("simulation_teaser", ctx.snapshot_id, str(run["id"])),
            lambda: service.simulation_teaser(conn, run),
        )
        if run is not None
        else None
    )
    if teaser is None:
        return Response(status_code=204, headers={"Cache-Control": CACHE_CONTROL})
    response.headers["Cache-Control"] = CACHE_CONTROL
    return teaser
