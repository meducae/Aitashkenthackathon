"""Production must be able to start: every module it requires exists, and planned modules are named as such."""

from __future__ import annotations

from xray import app_modules


def test_every_module_required_in_production_has_a_router() -> None:
    for name in app_modules.REQUIRED_IN_PROD:
        assert app_modules._exists(f"xray.modules.{name}.router"), name


def test_planned_modules_are_listed_but_not_required() -> None:
    for name in app_modules.PLANNED:
        assert name in app_modules.MODULES and name not in app_modules.REQUIRED_IN_PROD
        # The day a planned module gets a router, it must leave PLANNED so production requires it.
        assert not app_modules._exists(f"xray.modules.{name}.router"), (
            f"{name} exists now: remove it from PLANNED"
        )


def test_production_loads_every_router() -> None:
    assert len(app_modules.load_routers("prod")) >= len(app_modules.REQUIRED_IN_PROD)
