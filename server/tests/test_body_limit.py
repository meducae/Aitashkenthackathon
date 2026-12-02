"""A body without Content-Length (chunked transfer) is stopped at the limit as it streams in (review L9)."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from xray.app import app as real_app
from xray.core.middleware import StreamingBodyLimitMiddleware


def _app(limit: int) -> FastAPI:
    app = FastAPI()
    app.add_middleware(StreamingBodyLimitMiddleware, max_body_bytes=limit)

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"bytes": len(await request.body())}

    return app


def _chunks(total: int, size: int = 256) -> Iterator[bytes]:
    sent = 0
    while sent < total:
        n = min(size, total - sent)
        sent += n
        yield b"x" * n


def test_chunked_body_over_the_limit_is_refused() -> None:
    with TestClient(_app(1024)) as client:
        response = client.post("/echo", content=_chunks(4096))
    assert response.status_code == 413


def test_chunked_body_under_the_limit_passes() -> None:
    with TestClient(_app(1024)) as client:
        response = client.post("/echo", content=_chunks(1000))
    assert response.status_code == 200 and response.json() == {"bytes": 1000}


def test_the_real_app_runs_the_cap_inside_the_request_context() -> None:
    names = [getattr(m.cls, "__name__", "") for m in real_app.user_middleware]
    # Starlette lists the outermost middleware first.
    assert names.index("RequestContextMiddleware") < names.index("StreamingBodyLimitMiddleware")
