"""Tests for the Checkmate API client."""

from __future__ import annotations

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest

from custom_components.checkmate.api import (
    CheckmateAuthError,
    CheckmateClient,
    CheckmateConnectionError,
    CheckmateKeyInfo,
    CheckmateMonitor,
    CheckmateScopeError,
    CheckmateUnsupportedError,
    is_api_key,
    normalize_url,
)

from .conftest import API_KEY, BASE_URL, CURRENT, STATUS, TEAM_ID, envelope, mock_api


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


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("ckm_abc_def", True),
        ("  ckm_abc_def ", True),
        ("eyJhbGciOiJIUzI1NiJ9.x.y", False),
        ("", False),
    ],
)
def test_is_api_key(given: str, expected: bool) -> None:
    """Only ckm_ keys count; login tokens are turned away before any request."""
    assert is_api_key(given) is expected


def client(hass: HomeAssistant) -> CheckmateClient:
    return CheckmateClient(async_get_clientsession(hass), BASE_URL, API_KEY)


async def test_get_monitors(hass: HomeAssistant, aioclient_mock) -> None:
    """One call to /monitors/team/status returns every monitor."""
    mock_api(aioclient_mock)

    monitors = await client(hass).async_get_monitors()

    assert set(monitors) == {"m1", "m2", "m3"}
    home = monitors["m1"]
    assert home == CheckmateMonitor("m1", "Home page", "http", "up", 120, 99.88)
    assert monitors["m2"].uptime == 50
    assert monitors["m2"].response_time is None  # failed check: no fake 0 ms
    assert monitors["m3"].response_time is None  # never checked
    assert monitors["m3"].uptime is None

    assert aioclient_mock.call_count == 1
    headers = aioclient_mock.mock_calls[0][3]
    assert headers["Authorization"] == f"Bearer {API_KEY}"


async def test_get_key_info(hass: HomeAssistant, aioclient_mock) -> None:
    """/api-keys/current gives the team, the version and the scopes."""
    mock_api(aioclient_mock)

    info = await client(hass).async_get_key_info()

    assert info == CheckmateKeyInfo("4.2.0", TEAM_ID, "Home Assistant", ("*:read",))
    assert info.can_read_monitors


@pytest.mark.parametrize(
    ("scopes", "allowed"),
    [
        (("*:read",), True),
        (("monitors:read", "incidents:read"), True),
        (("*:read", "*:write"), True),
        (("incidents:read",), False),
        (("*:write",), False),
        ((), False),
    ],
)
def test_can_read_monitors(scopes: tuple[str, ...], allowed: bool) -> None:
    """Matches Checkmate's scopeAllows for monitors:read."""
    assert CheckmateKeyInfo("4.2.0", TEAM_ID, "k", scopes).can_read_monitors is allowed


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, CheckmateAuthError),
        (403, CheckmateScopeError),
        (404, CheckmateUnsupportedError),
    ],
)
async def test_http_errors(hass: HomeAssistant, aioclient_mock, status: int, error) -> None:
    """401 is a bad key, 403 a key without the scope, 404 a Checkmate without API keys."""
    aioclient_mock.get(CURRENT, status=status)
    with pytest.raises(error):
        await client(hass).async_get_key_info()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": 500},
        {"status": 429},
        {"exc": aiohttp.ClientError()},
        {"exc": TimeoutError()},
        {"text": "<html>not checkmate</html>"},
        {"json": {"unexpected": True}},
        {"json": envelope({"not": "a list"})},
    ],
)
async def test_connection_problems(hass: HomeAssistant, aioclient_mock, kwargs) -> None:
    """Server errors, rate limits, network errors and non-Checkmate answers."""
    aioclient_mock.get(STATUS, **kwargs)
    with pytest.raises(CheckmateConnectionError):
        await client(hass).async_get_monitors()


def test_monitor_page_url(hass: HomeAssistant) -> None:
    """Hardware monitors link to the infrastructure page, others to uptime."""
    c = CheckmateClient(None, BASE_URL, API_KEY)  # type: ignore[arg-type]

    def make(type_: str) -> CheckmateMonitor:
        return CheckmateMonitor("abc", "x", type_, "up", None, None)

    assert c.monitor_page_url(make("http")) == f"{BASE_URL}/uptime/abc"
    assert c.monitor_page_url(make("hardware")) == f"{BASE_URL}/infrastructure/abc"
