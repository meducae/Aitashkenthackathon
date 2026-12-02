"""/public: anonymous, rate-limited read API for the landing page (contract: xray/contracts/public.py).

No route here authenticates or reads the session: they return observed-class aggregates of the current snapshot
(and, in the teaser, a labelled simulation result). Results are cached per snapshot id; the per-IP limit applies to
every route before any work is done."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import APIRouter, Depends, Path, Request, Response
from sqlalchemy import Connection

from xray.contracts.public import (
    PublicEvidence,
    PublicHighlights,
    PublicRegistryCoverage,
    PublicSimulationTeaser,
)
from xray.core.db import DB
from xray.core.errors import NotFound, TooManyRequests
from xray.modules.iam.deps import client_ip
from xray.modules.public import evidence as evidence_service
from xray.modules.public import numbers, service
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
def get_highlights(
    response: Response, ctx: AnalyticsContextImpl = Depends(snapshot), conn: Connection = DB
) -> PublicHighlights:
    response.headers["Cache-Control"] = CACHE_CONTROL
    return cache.get_or_compute(
        ("highlights", ctx.snapshot_id), lambda: service.highlights(conn, ctx.duck(), ctx.snapshot_id)
    )


NUMBER_ID = Path(pattern=numbers.NUMBER_ID.pattern, max_length=96, description="e.g. cbu.base_rate")


def _evidence(number_id: str, ctx: AnalyticsContextImpl, conn: Connection) -> PublicEvidence:
    if not numbers.known(number_id):
        raise NotFound("Bu ko‘rsatkich joriy ma’lumotlarda yo‘q.", code="unknown_number")

    def compute() -> PublicEvidence | None:
        con = ctx.duck()
        number = numbers.find(con, number_id)
        if number is None:
            return None
        today = service.freshness_date(con)
        stale = today is not None and numbers.is_stale(
            number.as_of, numbers.cadence_of(number.source_id), today
        )
        return evidence_service.evidence(conn, number, ctx.snapshot_id, stale=stale)

    found = cache.get_or_compute(("evidence", ctx.snapshot_id, number_id), compute)
    if found is None:
        raise NotFound("Bu ko‘rsatkich joriy ma’lumotlarda yo‘q.", code="unknown_number")
    return found


@router.get(
    "/evidence/{number_id}",
    response_model=PublicEvidence,
    summary="Ko‘rsatkich isboti: manba fayllari, aniq qatorlar, formula va metod versiyasi",
)
def get_evidence(
    response: Response,
    number_id: str = NUMBER_ID,
    ctx: AnalyticsContextImpl = Depends(snapshot),
    conn: Connection = DB,
) -> PublicEvidence:
    response.headers["Cache-Control"] = CACHE_CONTROL
    return _evidence(number_id, ctx, conn)


@router.get(
    "/evidence/{number_id}/pack",
    response_class=Response,
    responses={
        200: {"content": {"application/zip": {}}, "description": "rows.csv, sources.csv, method.json"}
    },
    summary="Ko‘rsatkich isboti to‘plami (zip)",
)
def get_evidence_pack(
    number_id: str = NUMBER_ID, ctx: AnalyticsContextImpl = Depends(snapshot), conn: Connection = DB
) -> Response:
    ev = _evidence(number_id, ctx, conn)
    data = cache.get_or_compute(
        ("evidence_pack", ctx.snapshot_id, number_id), lambda: evidence_service.pack(ev)
    )
    name = f"isbot-{number_id.replace('~', '-')}-{ctx.snapshot_id}.zip"
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": CACHE_CONTROL},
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
            lambda: (
                service.simulation_teaser(conn, run)
                if service.sources_admissible(ctx.duck(), run["calibration_targets"] or {})
                else None
            ),
        )
        if run is not None
        else None
    )
    if teaser is None:
        return Response(status_code=204, headers={"Cache-Control": CACHE_CONTROL})
    response.headers["Cache-Control"] = CACHE_CONTROL
    return teaser
