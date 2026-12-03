"""Polite HTTP access to public sources.

Every network fetch of the platform goes through `PoliteClient`:
  * it refuses to run unless `XRAY_ALLOW_NETWORK_SOURCES=true` (tests inject a mock transport instead);
  * it sends a generic User-Agent that names no person, team or project;
  * it keeps at most one request per `min_interval_s` per host across the process (default 1 s);
  * it reads robots.txt once per host and refuses disallowed paths, with RFC 9309 semantics (groups for the same agent
    are merged, the longest matching rule wins, Allow wins a tie; a missing robots.txt allows everything). The
    standard library's parser reads only the first `*` group and takes the first match, which on uzex.uz (an
    `Allow: /` group before the Disallow group) would allow /Trade/OffersSum;
  * it retries transport errors, 429 and 5xx with exponential backoff (Retry-After honoured), at most `retries` times;
  * it caps the response size and returns the bytes with their sha256 and the retrieval time.
"""

from __future__ import annotations

import hashlib
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

import httpx

from xray.core.timeutil import utcnow
from xray.settings import Settings, get_settings

USER_AGENT = "Mozilla/5.0 (compatible; xray-public-data-client/1.0)"  # names no person, team or project
DEFAULT_MAX_BYTES = 25 * 1024 * 1024

ROBOTS_AGENT = "xray-public-data-client"  # the product token of USER_AGENT

_host_lock = threading.Lock()


@dataclass(frozen=True)
class RobotsRules:
    """The rules of robots.txt that apply to this client (RFC 9309)."""

    rules: tuple[tuple[bool, re.Pattern[str], int], ...]  # (allow, compiled path pattern, pattern length)

    @classmethod
    def parse(cls, text: str, product_token: str = ROBOTS_AGENT) -> RobotsRules:
        groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
        agents: list[str] = []
        rules: list[tuple[bool, str]] = []
        for raw in text.lstrip("\ufeff").splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            name, value = (part.strip() for part in line.split(":", 1))
            name = name.lower()
            if name == "user-agent":
                if rules:  # a user-agent line after rules starts a new group
                    groups.append((agents, rules))
                    agents, rules = [], []
                agents.append(value.lower())
            elif name in ("allow", "disallow") and agents and value:  # an empty Disallow is no rule
                rules.append((name == "allow", value))
        if agents:
            groups.append((agents, rules))
        token = product_token.lower()
        specific = [r for a, rs in groups if token in a for r in rs]
        chosen = (
            specific
            if any(token in a for a, _ in groups)
            else [r for a, rs in groups if "*" in a for r in rs]
        )
        return cls(tuple((allow, _pattern(value), len(value)) for allow, value in chosen))

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        best: tuple[int, bool] | None = None
        for allow, pattern, length in self.rules:
            if pattern.match(target) and (best is None or length > best[0] or (length == best[0] and allow)):
                best = (length, allow)
        return True if best is None else best[1]


def _pattern(value: str) -> re.Pattern[str]:
    anchored = value.endswith("$")
    body = re.escape(value[:-1] if anchored else value).replace(r"\*", ".*")
    return re.compile(body + ("$" if anchored else ""))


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


# Uzbek wording for transport failures (the run's error is shown on /manbalar); the exception type stays in brackets.
TRANSPORT_REASONS_UZ: dict[type[httpx.TransportError], str] = {
    httpx.ConnectTimeout: "serverga ulanib bo‘lmadi: javob kutish vaqti tugadi",
    httpx.ConnectError: "serverga ulanib bo‘lmadi",
    httpx.ReadTimeout: "server javobi kutilgan vaqtda kelmadi",
}
# Connection-level failures: the host is unreachable from here, not slow on one page.
UNREACHABLE = (httpx.ConnectTimeout, httpx.ConnectError)


def transport_reason(exc: httpx.TransportError) -> str:
    text = next((t for kind, t in TRANSPORT_REASONS_UZ.items() if isinstance(exc, kind)), "tarmoq xatosi")
    return f"{text} ({type(exc).__name__})"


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
    _robots: dict[str, RobotsRules | None] = field(default_factory=dict)
    # Hosts that refused every connection attempt in this client's life (a daily pass shares one client): their later
    # requests fail at once instead of waiting out timeouts and retries again for every URL.
    _down: dict[str, FetchFailed] = field(default_factory=dict)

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
            parsed: RobotsRules | None = None
            try:
                result = self._get(f"{host}/robots.txt", check_robots=False)
                body = result.content.decode("utf-8", errors="replace")
                if result.status == 200 and "<html" not in body[:500].lower():
                    parsed = RobotsRules.parse(body)  # otherwise no robots.txt: nothing is disallowed
            except FetchFailed as exc:
                if exc.status is None or not 400 <= exc.status < 500:
                    raise
            self._robots[host] = parsed
        robots = self._robots[host]
        return True if robots is None else robots.allowed(url)

    def get(self, url: str) -> FetchResult:
        return self._get(url, check_robots=True)

    def _get(self, url: str, *, check_robots: bool) -> FetchResult:
        if check_robots and not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt disallows {url}")
        host = urlsplit(url).netloc
        if host in self._down:
            raise FetchFailed(
                url,
                f"{host} bilan bu yurishda ulanib bo‘lmadi, so‘rov yuborilmadi ({self._down[host].reason})",
            )
        last_error = "unknown"
        last_status: int | None = None
        unreachable = True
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
                            unreachable = False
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
                    last_error = transport_reason(exc)
                    unreachable = unreachable and isinstance(exc, UNREACHABLE)
                if attempt <= self.retries:
                    delay = retry_after if retry_after is not None else min(30.0, 2.0 ** (attempt - 1))
                    self.sleep(delay)  # type: ignore[operator]
        failed = FetchFailed(url, last_error, last_status)
        if unreachable:
            self._down[host] = failed
        raise failed
