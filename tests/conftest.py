"""Shared fixtures for the Checkmate tests."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.checkmate.const import DOMAIN

BASE_URL = "https://checkmate.example.com"
API = f"{BASE_URL}/api/v1"
API_KEY = "test-api-key"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load integrations from custom_components in every test."""


def monitor(
    monitor_id: str,
    name: str,
    *,
    status: str = "up",
    type_: str = "http",
    checks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """A monitor as /monitors/team returns it (only the fields we read)."""
    return {
        "id": monitor_id,
        "name": name,
        "type": type_,
        "url": f"https://{name.lower().replace(' ', '-')}.example.com",
        "status": status,
        "isActive": status != "paused",
        "recentChecks": checks if checks is not None else [],
    }


MONITORS = [
    monitor(
        "m1",
        "Home page",
        checks=[
            {"status": True, "responseTime": 250, "createdAt": "2026-12-02T10:00:00.000Z"},
            {"status": True, "responseTime": 120, "createdAt": "2026-12-02T10:01:00.000Z"},
        ],
    ),
    monitor(
        "m2",
        "NAS",
        status="down",
        type_="ping",
        checks=[{"status": False, "responseTime": 0, "createdAt": "2026-12-02T10:01:00.000Z"}],
    ),
    monitor("m3", "Backups", status="paused"),
]

WITH_CHECKS = {
    "summary": None,
    "count": 3,
    "monitors": [
        {"id": "m1", "uptimePercentage": 0.99876},
        {"id": "m2", "uptimePercentage": 0.5},
        {"id": "m3"},
    ],
}


def envelope(data: Any) -> dict[str, Any]:
    """Wrap data the way every Checkmate endpoint does."""
    return {"success": True, "msg": "ok", "data": data}


def mock_api(aioclient_mock, monitors=None, with_checks=None) -> None:
    """Register both endpoints the client calls."""
    aioclient_mock.get(f"{API}/monitors/team", json=envelope(monitors or MONITORS))
    aioclient_mock.get(
        f"{API}/monitors/team/with-checks",
        params={"page": 0, "rowsPerPage": 100},
        json=envelope(with_checks or WITH_CHECKS),
    )


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A configured Checkmate instance."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="checkmate.example.com",
        unique_id=BASE_URL,
        data={CONF_URL: BASE_URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True},
    )


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Skip the real setup when testing the config flow."""
    with patch("custom_components.checkmate.async_setup_entry", return_value=True) as mock:
        yield mock
