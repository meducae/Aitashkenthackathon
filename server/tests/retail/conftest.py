"""Retail test fixtures. `xray.app_modules` (lead-owned) does not list the retail module yet, so the tests mount its
router on the session app once."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from retail_helpers import BASE


@pytest.fixture(scope="session")
def retail_app(app):  # type: ignore[no-untyped-def]
    from xray.modules.retail.router import router

    if not any(getattr(r, "path", "").startswith(f"{BASE}/retail/") for r in app.routes):
        app.include_router(router, prefix=BASE)
    return app


@pytest.fixture()
def rclient(retail_app) -> Iterator[Any]:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    with TestClient(retail_app) as c:
        yield c
