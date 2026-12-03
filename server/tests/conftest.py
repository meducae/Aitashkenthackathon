"""Test infrastructure.

Each pytest session creates its own PostgreSQL database (xray_test_<pid>_<rand>) on the dev server, applies the real
Alembic migrations to it and drops it afterwards, so parallel runs in several worktrees never collide. The admin URL
comes from XRAY_TEST_ADMIN_URL (default: the dev compose database)."""

from __future__ import annotations

import os
import secrets
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

ADMIN_URL = os.environ.get("XRAY_TEST_ADMIN_URL", "postgresql+psycopg://xray:xray@127.0.0.1:54330/xray")
_DB_NAME = f"xray_test_{os.getpid()}_{secrets.token_hex(3)}"
_TEST_URL = ADMIN_URL.rsplit("/", 1)[0] + f"/{_DB_NAME}"


def _admin_engine():  # type: ignore[no-untyped-def]
    return create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")


def pytest_configure(config: pytest.Config) -> None:
    os.environ["XRAY_ENV"] = "test"
    os.environ["XRAY_DATABASE_URL"] = _TEST_URL
    os.environ["XRAY_COOKIE_SECURE"] = "false"
    os.environ.setdefault("XRAY_LOG_FORMAT", "text")
    os.environ.setdefault("XRAY_LOG_LEVEL", "WARNING")
    tmp_var = Path(config.rootpath) / ".pytest_var" / _DB_NAME
    os.environ["XRAY_VAR_DIR"] = str(tmp_var)
    # Never let tests reach the live model by accident.
    os.environ.pop("ANTHROPIC_API_KEY", None) if os.environ.get("XRAY_LIVE_TESTS") != "1" else None


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    admin = _admin_engine()
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{_DB_NAME}"'))
    try:
        from alembic import command
        from alembic.config import Config

        root = Path(__file__).resolve().parents[1]
        cfg = Config(str(root / "alembic.ini"))
        cfg.set_main_option("script_location", str(root / "src" / "xray" / "db" / "migrations"))
        cfg.attributes["database_url"] = _TEST_URL
        command.upgrade(cfg, "head")
        yield _TEST_URL
    finally:
        from xray.core.db import get_engine

        get_engine().dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{_DB_NAME}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture(scope="session")
def engine(database_url: str):  # type: ignore[no-untyped-def]
    from xray.core.db import get_engine
    from xray.settings import get_settings

    get_settings.cache_clear()
    get_engine.cache_clear()
    eng = get_engine()
    assert str(eng.url).endswith(_DB_NAME)
    return eng


@pytest.fixture(scope="session")
def app(engine):  # type: ignore[no-untyped-def]
    from xray.app import create_app

    return create_app()


@pytest.fixture()
def client(app):  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c


class Users:
    """Creates users with roles on demand and logs them in on a TestClient."""

    def __init__(self, engine) -> None:  # type: ignore[no-untyped-def]
        self.engine = engine

    def create(
        self, roles: list[str], username: str | None = None, password: str = "correct-horse-battery-9"
    ) -> str:
        from xray.modules.iam.service import create_user, sync_roles

        username = username or f"u{secrets.token_hex(4)}"
        with self.engine.begin() as conn:
            sync_roles(conn)
            create_user(
                conn,
                username=username,
                display_name=username.title(),
                password=password,
                roles=roles,
                must_change_password=False,
            )
        return username

    def login(self, client, roles: list[str], password: str = "correct-horse-battery-9") -> dict:  # type: ignore[no-untyped-def]
        username = self.create(roles, password=password)
        resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        client.headers["X-CSRF-Token"] = body["csrf_token"]
        return body


@pytest.fixture(scope="session")
def users(engine) -> Users:  # type: ignore[no-untyped-def]
    return Users(engine)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    registry = os.environ.get("XRAY_REGISTRY_DIR")
    allow_network = os.environ.get("XRAY_ALLOW_NETWORK_TESTS") == "1"
    live = os.environ.get("XRAY_LIVE_TESTS") == "1"
    for item in items:
        if "dataset" in item.keywords and not (registry and Path(registry).exists()):
            item.add_marker(pytest.mark.skip(reason="XRAY_REGISTRY_DIR not set or missing"))
        if "network" in item.keywords and not allow_network:
            item.add_marker(pytest.mark.skip(reason="set XRAY_ALLOW_NETWORK_TESTS=1"))
        if "live" in item.keywords and not live:
            item.add_marker(
                pytest.mark.skip(reason="live Anthropic tests: set XRAY_LIVE_TESTS=1 and ANTHROPIC_API_KEY")
            )


sys.dont_write_bytecode = True
