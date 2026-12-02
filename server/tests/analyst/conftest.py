"""Analyst tests. `live` tests call the real Anthropic API; tests/conftest.py skips them unless XRAY_LIVE_TESTS=1
(and ANTHROPIC_API_KEY is set). The marker is registered here because pyproject.toml runs with --strict-markers."""

from __future__ import annotations

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "live: calls the real Anthropic API; skipped unless XRAY_LIVE_TESTS=1 and ANTHROPIC_API_KEY are set",
    )
