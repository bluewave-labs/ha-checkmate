"""Tests for the Checkmate API client."""

from __future__ import annotations

from datetime import UTC, datetime

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest

from custom_components.checkmate.api import (
    CheckmateAuthError,
    CheckmateClient,
    CheckmateConnectionError,
    CheckmateMonitor,
    normalize_url,
)

from .conftest import API, API_KEY, BASE_URL, WITH_CHECKS, envelope, mock_api, monitor


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("https://checkmate.example.com", "https://checkmate.example.com"),
        ("https://checkmate.example.com/", "https://checkmate.example.com"),
        ("checkmate.example.com", "https://checkmate.example.com"),
        ("https://checkmate.example.com/api/v1/", "https://checkmate.example.com"),
        ("http://192.168.1.10:52345", "http://192.168.1.10:52345"),
        ("  https://example.com/checkmate  ", "https://example.com/checkmate"),
    ],
)
def test_normalize_url(given: str, expected: str) -> None:
    """URLs are reduced to scheme, host and base path."""
    assert normalize_url(given) == expected


@pytest.mark.parametrize("given", ["", "ftp://example.com", "https://"])
def test_normalize_url_rejects(given: str) -> None:
    """Anything that is not an http(s) URL with a host is rejected."""
    with pytest.raises(ValueError):
        normalize_url(given)


def client(hass: HomeAssistant) -> CheckmateClient:
    return CheckmateClient(async_get_clientsession(hass), BASE_URL, API_KEY)


async def test_get_monitors_merges_both_endpoints(hass: HomeAssistant, aioclient_mock) -> None:
    """Status and checks come from /team, uptime from /team/with-checks."""
    mock_api(aioclient_mock)

    monitors = await client(hass).async_get_monitors()

    assert set(monitors) == {"m1", "m2", "m3"}
    home = monitors["m1"]
    assert home.name == "Home page"
    assert home.status == "up"
    assert home.response_time == 120  # newest check is the last one
    assert home.last_check == datetime(2026, 12, 2, 10, 1, tzinfo=UTC)
    assert home.uptime == 99.88  # fraction turned into a percentage
    assert monitors["m2"].uptime == 50
    assert monitors["m2"].response_time is None  # latest check failed: no fake 0 ms
    assert monitors["m3"].response_time is None  # no checks yet
    assert monitors["m3"].uptime is None  # no stats yet
    assert monitors["m3"].is_active is False

    headers = aioclient_mock.mock_calls[0][3]
    assert headers["Authorization"] == f"Bearer {API_KEY}"


async def test_uptime_is_paginated(hass: HomeAssistant, aioclient_mock) -> None:
    """More than 100 monitors are read page by page until `count` is reached."""
    monitors = [monitor(f"m{i}", f"Monitor {i}") for i in range(150)]
    aioclient_mock.get(f"{API}/monitors/team", json=envelope(monitors))
    for page, ids in enumerate([range(100), range(100, 150)]):
        aioclient_mock.get(
            f"{API}/monitors/team/with-checks",
            params={"page": page, "rowsPerPage": 100},
            json=envelope(
                {
                    "summary": None,
                    "count": 150,
                    "monitors": [{"id": f"m{i}", "uptimePercentage": 1} for i in ids],
                }
            ),
        )

    result = await client(hass).async_get_monitors()

    assert len(result) == 150
    assert result["m149"].uptime == 100
    assert aioclient_mock.call_count == 3


@pytest.mark.parametrize("status", [401, 403])
async def test_rejected_key(hass: HomeAssistant, aioclient_mock, status: int) -> None:
    """401 and 403 mean the key is no good."""
    aioclient_mock.get(f"{API}/monitors/team", status=status)
    with pytest.raises(CheckmateAuthError):
        await client(hass).async_get_monitors()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": 500},
        {"status": 404},
        {"exc": aiohttp.ClientError()},
        {"exc": TimeoutError()},
        {"text": "<html>not checkmate</html>"},
        {"json": {"unexpected": True}},
        {"json": envelope({"not": "a list"})},
    ],
)
async def test_connection_problems(hass: HomeAssistant, aioclient_mock, kwargs) -> None:
    """Server errors, network errors and non-Checkmate answers are connection errors."""
    aioclient_mock.get(f"{API}/monitors/team", **kwargs)
    aioclient_mock.get(
        f"{API}/monitors/team/with-checks",
        params={"page": 0, "rowsPerPage": 100},
        json=envelope(WITH_CHECKS),
    )
    with pytest.raises(CheckmateConnectionError):
        await client(hass).async_get_monitors()


def test_monitor_page_url(hass: HomeAssistant) -> None:
    """Hardware monitors link to the infrastructure page, others to uptime."""
    c = CheckmateClient(None, BASE_URL, API_KEY)  # type: ignore[arg-type]

    def make(type_: str) -> CheckmateMonitor:
        return CheckmateMonitor("abc", "x", type_, "", "up", True, None, None, None)

    assert c.monitor_page_url(make("http")) == f"{BASE_URL}/uptime/abc"
    assert c.monitor_page_url(make("hardware")) == f"{BASE_URL}/infrastructure/abc"
