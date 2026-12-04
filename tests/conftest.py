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
STATUS = f"{API}/monitors/team/status"
CURRENT = f"{API}/api-keys/current"
API_KEY = "ckm_AAAAAAAAAAAA_secret"
TEAM_ID = "65f1c2a4d8b9e01234567890"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load integrations from custom_components in every test."""


def monitor(
    monitor_id: str,
    name: str,
    *,
    status: str = "up",
    type_: str = "http",
    **stats: Any,
) -> dict[str, Any]:
    """A monitor as /monitors/team/status returns it."""
    return {"id": monitor_id, "name": name, "type": type_, "status": status, **stats}


MONITORS = [
    monitor(
        "m1",
        "Home page",
        uptimePercentage=0.99876,
        avgResponseTime=180.5,
        lastResponseTime=120,
        lastCheckTimestamp=1796333992428,
    ),
    # A failed check is recorded as 0 ms.
    monitor(
        "m2",
        "NAS",
        status="down",
        type_="ping",
        uptimePercentage=0.5,
        lastResponseTime=0,
        lastCheckTimestamp=1796333992428,
    ),
    # Never checked: the stats fields are missing.
    monitor("m3", "Backups", status="paused"),
]

KEY_INFO = {"version": "4.2.0", "teamId": TEAM_ID, "name": "Home Assistant", "scopes": ["*:read"]}


def envelope(data: Any) -> dict[str, Any]:
    """Wrap data the way every Checkmate endpoint does."""
    return {"success": True, "msg": "ok", "data": data}


def mock_api(aioclient_mock, monitors=None, key_info=None) -> None:
    """Register both endpoints the integration calls."""
    aioclient_mock.get(STATUS, json=envelope(MONITORS if monitors is None else monitors))
    aioclient_mock.get(CURRENT, json=envelope(key_info or KEY_INFO))


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A configured Checkmate instance."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="checkmate.example.com",
        unique_id=TEAM_ID,
        data={CONF_URL: BASE_URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True},
    )


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Skip the real setup when testing the config flow."""
    with patch("custom_components.checkmate.async_setup_entry", return_value=True) as mock:
        yield mock
