"""Polite HTTP access to public sources.

Every network fetch of the platform goes through `PoliteClient`:
  * it refuses to run unless `XRAY_ALLOW_NETWORK_SOURCES=true` (tests inject a mock transport instead);
  * it sends a generic User-Agent that names no person, team or project;
  * it keeps at most one request per `min_interval_s` per host across the process (default 1 s);
  * it reads robots.txt once per host and refuses disallowed paths (a missing robots.txt allows everything);
  * it retries transport errors, 429 and 5xx with exponential backoff (Retry-After honoured), at most `retries` times;
  * it caps the response size and returns the bytes with their sha256 and the retrieval time.
"""

from __future__ import annotations

import hashlib
import threading
import time
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

import httpx

from xray.core.timeutil import utcnow
from xray.settings import Settings, get_settings

USER_AGENT = "Mozilla/5.0 (compatible; xray-public-data-client/1.0)"
DEFAULT_MAX_BYTES = 25 * 1024 * 1024

_host_lock = threading.Lock()
_last_request: dict[str, float] = {}


class NetworkDisabled(RuntimeError):
    """Network sources are switched off (XRAY_ALLOW_NETWORK_SOURCES is not true)."""


class RobotsDisallowed(RuntimeError):
    pass


class FetchFailed(RuntimeError):
    def __init__(self, url: str, reason: str, status: int | None = None) -> None:
        super().__init__(f"{url}: {reason}")
        self.url = url
        self.reason = reason
        self.status = status


@dataclass(frozen=True)
class FetchResult:
    url: str
    final_url: str
    status: int
    content: bytes
    content_type: str | None
    retrieved_at: datetime
    sha256: str
    attempts: int


@dataclass
class PoliteClient:
    settings: Settings = field(default_factory=get_settings)
    min_interval_s: float = 1.0
    timeout_s: float = 30.0
    retries: int = 3
    max_bytes: int = DEFAULT_MAX_BYTES
    respect_robots: bool = True
    transport: httpx.BaseTransport | None = None  # tests inject httpx.MockTransport
    sleep: object = time.sleep  # tests replace it to keep runs fast
    _robots: dict[str, urllib.robotparser.RobotFileParser | None] = field(default_factory=dict)

    def _client(self, on_request: Callable[[httpx.Request], None] | None = None) -> httpx.Client:
        if self.transport is None and not self.settings.allow_network_sources:
            raise NetworkDisabled("Tarmoq manbalari o‘chirilgan (XRAY_ALLOW_NETWORK_SOURCES).")
        return httpx.Client(
            transport=self.transport,
            timeout=self.timeout_s,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "uz,ru;q=0.8,en;q=0.5"},
            event_hooks={"request": [on_request]} if on_request else None,
        )

    def _wait_turn(self, host: str) -> None:
        with _host_lock:
            last = _last_request.get(host)
            now = time.monotonic()
            if last is not None and now - last < self.min_interval_s:
                self.sleep(self.min_interval_s - (now - last))  # type: ignore[operator]
            _last_request[host] = time.monotonic()

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            parser: urllib.robotparser.RobotFileParser | None = urllib.robotparser.RobotFileParser()
            try:
                result = self._get(f"{host}/robots.txt", check_robots=False)
                body = result.content.decode("utf-8", errors="replace")
                looks_like_robots = result.status == 200 and "<html" not in body[:500].lower()
                if looks_like_robots and parser is not None:
                    parser.parse(body.splitlines())
                else:
                    parser = None  # no robots.txt: nothing is disallowed
            except FetchFailed as exc:
                if exc.status is not None and 400 <= exc.status < 500:
                    parser = None
                else:
                    raise
            self._robots[host] = parser
        robots = self._robots[host]
        return True if robots is None else robots.can_fetch(USER_AGENT, url)

    def get(self, url: str) -> FetchResult:
        return self._get(url, check_robots=True)

    def _get(self, url: str, *, check_robots: bool) -> FetchResult:
        if check_robots and not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt disallows {url}")
        host = urlsplit(url).netloc
        last_error = "unknown"
        last_status: int | None = None
        first = httpx.URL(url)

        def on_redirect(request: httpx.Request) -> None:
            """Every redirect hop is checked against its host's robots.txt and paced like a first request."""
            if request.url == first:
                return
            if check_robots and not self.allowed(str(request.url)):
                raise RobotsDisallowed(f"robots.txt disallows the redirect to {request.url}")
            self._wait_turn(request.url.netloc.decode("ascii"))

        with self._client(on_redirect) as client:
            for attempt in range(1, self.retries + 2):
                self._wait_turn(host)
                retry_after: float | None = None
                try:
                    with client.stream("GET", url) as response:
                        if response.status_code == 429 or response.status_code >= 500:
                            last_status = response.status_code
                            last_error = f"HTTP {response.status_code}"
                            header = response.headers.get("retry-after")
                            retry_after = float(header) if header and header.isdigit() else None
                        else:
                            chunks: list[bytes] = []
                            size = 0
                            for chunk in response.iter_bytes():
                                size += len(chunk)
                                if size > self.max_bytes:
                                    raise FetchFailed(url, f"javob {self.max_bytes} baytdan katta")
                                chunks.append(chunk)
                            content = b"".join(chunks)
                            if response.status_code >= 400:
                                raise FetchFailed(url, f"HTTP {response.status_code}", response.status_code)
                            return FetchResult(
                                url=url,
                                final_url=str(response.url),
                                status=response.status_code,
                                content=content,
                                content_type=response.headers.get("content-type"),
                                retrieved_at=utcnow(),
                                sha256=hashlib.sha256(content).hexdigest(),
                                attempts=attempt,
                            )
                except httpx.TransportError as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                if attempt <= self.retries:
                    delay = retry_after if retry_after is not None else min(30.0, 2.0 ** (attempt - 1))
                    self.sleep(delay)  # type: ignore[operator]
        raise FetchFailed(url, last_error, last_status)
