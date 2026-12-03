"""Analyst tests. `live` tests call the real Anthropic API; tests/conftest.py skips them unless XRAY_LIVE_TESTS=1
(and ANTHROPIC_API_KEY is set). The marker is registered here because pyproject.toml runs with --strict-markers."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import duckdb
import pytest
from analyst_helpers import FIXTURES, SNAPSHOT_ID, analyst_config
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from xray.contracts.tools import ToolContext
from xray.modules.analyst.tools import ToolEnv
from xray.modules.market_dna.testing import build_dna_world, build_reference_snapshot
from xray.warehouse.testing import build_fixture_snapshot


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "live: calls the real Anthropic API; skipped unless XRAY_LIVE_TESTS=1 and ANTHROPIC_API_KEY are set",
    )


@pytest.fixture(scope="module")
def analyst_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:  # type: ignore[no-untyped-def]
    """The synthetic fixture snapshot registered as the current ready snapshot for this module."""
    from xray.db.schema import ana
    from xray.modules.surveillance import service as surveillance
    from xray.warehouse.access import invalidate_cache
    from xray.warehouse.testing import build_fixture_snapshot

    path = tmp_path_factory.mktemp("analyst") / "fixture.duckdb"
    build_fixture_snapshot(path)
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(
            id=SNAPSHOT_ID,
            status="ready",
            code_version="test",
            inputs={"fixture": True},
            path=str(path),
            is_current=True,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[ana.snapshots.c.id],
                set_={"status": "ready", "path": str(path), "is_current": True},
            )
        )
    invalidate_cache()
    surveillance.clear_cache()
    yield path
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == SNAPSHOT_ID).values(is_current=False))
    invalidate_cache()


class _NoNetwork:
    """Stands in for the Anthropic client in every non-live analyst test: any provider call fails the test."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"analyst test reached the provider ({name}); use the replay fixture")


@pytest.fixture(autouse=True)
def fresh_analyst_caches() -> Iterator[None]:
    """The per-snapshot caches (analyst/cache.py) live for the process; every test starts without them, so a test
    that replaces a service is never answered from another test's cached result."""
    from xray.modules.analyst.cache import RESULTS, clear_availability

    RESULTS.clear()
    clear_availability()
    yield


@pytest.fixture(autouse=True)
def no_provider_network(request: pytest.FixtureRequest) -> Iterator[None]:
    if "live" in request.keywords or "app" not in request.fixturenames:
        yield
        return
    from xray.modules.analyst import router

    app = request.getfixturevalue("app")
    app.dependency_overrides[router.llm_client_factory] = lambda: lambda _cfg: _NoNetwork()
    yield
    app.dependency_overrides.pop(router.llm_client_factory, None)


@pytest.fixture()
def replay(app, no_provider_network) -> Iterator[Any]:  # type: ignore[no-untyped-def]
    """The recorded provider wired into the app (no network, no key)."""
    from xray.modules.analyst import router
    from xray.modules.analyst.replay import ReplayClient, load_dir

    client = ReplayClient(load_dir(FIXTURES))
    cfg = analyst_config()
    guard = app.dependency_overrides.get(router.llm_client_factory)
    app.dependency_overrides[router.analyst_config] = lambda: cfg
    app.dependency_overrides[router.llm_client_factory] = lambda: lambda _cfg: client
    yield client
    app.dependency_overrides.pop(router.analyst_config, None)
    if guard is not None:
        app.dependency_overrides[router.llm_client_factory] = guard


@pytest.fixture()
def scripted(app, no_provider_network) -> Iterator[Any]:  # type: ignore[no-untyped-def]
    """`scripted(steps, **config)` wires a FakeAnthropic with these steps and this configuration into the app."""
    from analyst_fakes import FakeAnthropic

    from xray.modules.analyst import router as analyst_router

    guard = app.dependency_overrides.get(analyst_router.llm_client_factory)

    def use(steps: list[Any], **config: Any) -> FakeAnthropic:
        fake = FakeAnthropic(steps)
        cfg = analyst_config(max_provider_retries=0, **config)
        app.dependency_overrides[analyst_router.analyst_config] = lambda: cfg
        app.dependency_overrides[analyst_router.llm_client_factory] = lambda: lambda _cfg: fake
        return fake

    yield use
    app.dependency_overrides.pop(analyst_router.analyst_config, None)
    if guard is not None:
        app.dependency_overrides[analyst_router.llm_client_factory] = guard


# ------------------------------------------------------------------- tool snapshots (tools_read and the regression suite)

REFERENCE_DIR = Path(__file__).resolve().parents[3] / "data" / "reference"


@pytest.fixture(scope="module")
def snapshots(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("analyst_local_markets")
    paths = {
        "world": base / "world.duckdb",
        "reference": base / "reference.duckdb",
        "plain": base / "plain.duckdb",
        "no_base": base / "no_base.duckdb",
    }
    build_dna_world(paths["world"])
    build_reference_snapshot(paths["reference"], REFERENCE_DIR)
    build_fixture_snapshot(paths["plain"])  # no district observations; per-seller exchange bounds
    build_fixture_snapshot(paths["no_base"])
    con = duckdb.connect(str(paths["no_base"]))
    con.execute(
        "DELETE FROM obs.price_observations WHERE price_type IN ('range_min', 'range_max', 'retail_shelf')"
    )
    con.close()
    return paths


@pytest.fixture()
def tool_context(engine, snapshots: dict[str, Path]) -> Iterator[Any]:  # type: ignore[no-untyped-def]
    envs: list[ToolEnv] = []

    def make(name: str, permissions: tuple[str, ...] = ("market.read",)) -> ToolContext:
        env = ToolEnv(f"snp_analyst_lm_{name}", str(snapshots[name]), engine)
        envs.append(env)
        return ToolContext(
            user_id=str(uuid4()),
            permissions=frozenset(permissions),
            snapshot_id=env.snapshot_id,
            session_state={},
            extras={"env": env},
        )

    yield make
    for env in envs:
        env.close()
