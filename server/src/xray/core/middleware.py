"""HTTP middleware: request ids, access logging with latency, security headers and a request-size ceiling."""

from __future__ import annotations

import logging
import re
import time
import uuid

from prometheus_client import Counter, Histogram
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from xray.core.errors import problem
from xray.core.logging import log_event, request_id_var, user_id_var

REQUESTS = Counter("xray_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram(
    "xray_http_request_seconds",
    "HTTP request latency",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)


def _route_template(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", "unmatched")


log = logging.getLogger("xray.http")
_VALID_RID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    # The API returns JSON and files only; nothing it serves should execute scripts.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
}


class RequestContextMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        super().__init__(app)
        self.max_body_bytes = max_body_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _VALID_RID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(rid)
        user_token = user_id_var.set(None)
        start = time.perf_counter()
        try:
            length = request.headers.get("content-length")
            if length is not None and length.isdigit() and int(length) > self.max_body_bytes:
                response: Response = problem(
                    413,
                    "payload_too_large",
                    "Payload too large",
                    f"The request body exceeds {self.max_body_bytes // (1024 * 1024)} MB.",
                )
            else:
                response = await call_next(request)
            elapsed = time.perf_counter() - start
            elapsed_ms = round(elapsed * 1000, 1)
            template = _route_template(request)
            REQUESTS.labels(request.method, template, str(response.status_code)).inc()
            LATENCY.labels(request.method, template).observe(elapsed)
            response.headers["X-Request-ID"] = rid
            for key, value in SECURITY_HEADERS.items():
                response.headers.setdefault(key, value)
            if request.url.path.startswith("/api/"):
                response.headers.setdefault("Cache-Control", "no-store")
            log_event(
                log,
                logging.INFO,
                "http.request",
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                ms=elapsed_ms,
            )
            return response
        finally:
            request_id_var.reset(token)
            user_id_var.reset(user_token)
