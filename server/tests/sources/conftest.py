"""Isolation in the shared per-run test database: the real CBU base-rate history these tests load is removed when the
module ends, so other modules' own test rates (e.g. surveillance's 5 % test rate) are the only rates they see.

The quarantined 2024 sugar file (ingest.QUARANTINED) stays these tests' fixture: enforcement is off per module, and
the tests of the entitlement rules switch it back on themselves."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import delete

from xray.db.schema import reg
from xray.modules.sources import ingest


@pytest.fixture(scope="module", autouse=True)
def _drop_loaded_reference_rates(engine: Any) -> Iterator[None]:
    yield
    with engine.begin() as conn:
        conn.execute(
            delete(reg.reference_rates).where(reg.reference_rates.c.source_url.startswith("https://cbu.uz/"))
        )


@pytest.fixture(scope="module", autouse=True)
def _quarantined_sugar_as_fixture() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(ingest, "ENFORCE_ENTITLEMENT", False)
        yield
