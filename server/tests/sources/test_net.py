"""The polite HTTP client: network gate, robots.txt, retries with backoff, size cap, per-host pacing."""

from __future__ import annotations

import httpx
import pytest

from xray.modules.sources import net
from xray.settings import Settings


def _client(handler, **kw):  # type: ignore[no-untyped-def]
    sleeps: list[float] = []
    client = net.PoliteClient(
        settings=Settings(allow_network_sources=False),
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
        **kw,
    )
    return client, sleeps


def test_network_is_off_without_the_setting() -> None:
    client = net.PoliteClient(settings=Settings(allow_network_sources=False))
    with pytest.raises(net.NetworkDisabled):
        client.get("https://example.org/x")


def test_robots_disallow_is_respected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200, text="User-agent: *\nDisallow: /Trade/Offer\nAllow: /Home/Monitoring\n"
            )
        return httpx.Response(200, text="ok")

    client, _ = _client(handler)
    assert client.get("https://uzex.test/Home/Monitoring?contractid=1").content == b"ok"
    with pytest.raises(net.RobotsDisallowed):
        client.get("https://uzex.test/Trade/OffersSum")


def test_missing_robots_allows_and_html_404_page_is_not_robots() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="<html><body>Object moved</body></html>")
        return httpx.Response(200, text="page")

    client, _ = _client(handler)
    assert client.get("https://lex.test/uz/docs/1").status == 200


def test_retries_5xx_with_backoff_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503)
        return httpx.Response(200, content=b"data")

    client, sleeps = _client(handler, min_interval_s=0.0)
    result = client.get("https://cbu.test/json/USD/2024-07-08/")
    assert result.attempts == 3 and result.content == b"data"
    assert sleeps[:2] == [1.0, 2.0]
    assert len(result.sha256) == 64


def test_gives_up_after_retries_and_caps_size() -> None:
    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404) if request.url.path == "/robots.txt" else httpx.Response(500)

    client, _ = _client(failing, retries=1, min_interval_s=0.0)
    with pytest.raises(net.FetchFailed) as info:
        client.get("https://x.test/a")
    assert info.value.status == 500

    def big(request: httpx.Request) -> httpx.Response:
        return (
            httpx.Response(404)
            if request.url.path == "/robots.txt"
            else httpx.Response(200, content=b"x" * 100)
        )

    client, _ = _client(big, max_bytes=10, min_interval_s=0.0)
    with pytest.raises(net.FetchFailed):
        client.get("https://y.test/a")


def test_client_errors_are_not_retried() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        calls["n"] += 1
        return httpx.Response(404)

    client, _ = _client(handler, min_interval_s=0.0)
    with pytest.raises(net.FetchFailed):
        client.get("https://z.test/missing")
    assert calls["n"] == 1


def test_a_redirect_into_a_disallowed_path_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /Trade/Offer\n")
        if request.url.path == "/home/monitoring":
            return httpx.Response(302, headers={"location": "https://uzex.test/Trade/OffersSum"})
        return httpx.Response(200, text="offers")

    client, sleeps = _client(handler)
    with pytest.raises(net.RobotsDisallowed):
        client.get("https://uzex.test/home/monitoring?contractid=1")


UZEX_ROBOTS = """\ufeffUser-agent: *
Allow: /

User-agent: *
Disallow: /Trade/Offer
Disallow: /Search/Index
Disallow: /Trade/OffersSum

Sitemap: https://uzex.uz/sitemap.xml
"""


def test_robots_groups_merge_and_the_longest_rule_wins() -> None:
    rules = net.RobotsRules.parse(
        UZEX_ROBOTS
    )  # uzex.uz's own layout: an Allow-all group before the Disallows
    assert not rules.allowed("https://uzex.uz/Trade/OffersSum?id=1")
    assert not rules.allowed("https://uzex.uz/Trade/Offer/123")
    assert rules.allowed("https://uzex.uz/home/monitoring?contractid=17065")
    assert rules.allowed("https://uzex.uz/Trade/ContractsSumNew?page=1")
    assert rules.allowed("https://uzex.uz/WeeklyQuotes?importId=114")
    anchored = net.RobotsRules.parse(
        "User-agent: *\nDisallow: /*.pdf$\nAllow: /docs/*.pdf$\nDisallow: /api/\n"
    )
    assert not anchored.allowed("https://x.test/a/b.pdf") and anchored.allowed("https://x.test/a/b.pdf?x=1")
    assert anchored.allowed("https://x.test/docs/b.pdf") and not anchored.allowed("https://x.test/api/v1")
    own = net.RobotsRules.parse(
        "User-agent: *\nDisallow: /\n\nUser-agent: xray-public-data-client\nAllow: /\n"
    )
    assert own.allowed("https://x.test/anything")  # a group naming this client replaces the * groups
