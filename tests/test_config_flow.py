"""Tests for the Checkmate config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock

import aiohttp
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.checkmate.const import DOMAIN

from .conftest import API_KEY, BASE_URL, CURRENT, KEY_INFO, TEAM_ID, envelope, mock_api

USER_INPUT = {CONF_URL: "checkmate.example.com/", CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
NEW_KEY = "ckm_BBBBBBBBBBBB_secret"


async def start(hass: HomeAssistant, user_input: dict = USER_INPUT):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


async def test_user_flow(hass: HomeAssistant, aioclient_mock, mock_setup_entry: AsyncMock) -> None:
    """A working URL and key create an entry for the key's team."""
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_API_KEY: f"  {API_KEY} "}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "checkmate.example.com"
    assert result["data"] == {CONF_URL: BASE_URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
    assert result["result"].unique_id == TEAM_ID
    assert len(mock_setup_entry.mock_calls) == 1


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"status": 401}, "invalid_auth"),
        ({"status": 403}, "invalid_auth"),
        ({"status": 404}, "unsupported_version"),
        ({"status": 500}, "cannot_connect"),
        ({"exc": aiohttp.ClientError()}, "cannot_connect"),
        ({"json": envelope({**KEY_INFO, "scopes": ["incidents:read"]})}, "missing_scope"),
        (
            {
                "exc": aiohttp.ClientSSLError(
                    aiohttp.client_reqrep.ConnectionKey(
                        "checkmate.example.com", 443, True, True, None, None, None
                    ),
                    OSError("certificate verify failed"),
                )
            },
            "ssl_error",
        ),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant, aioclient_mock, mock_setup_entry: AsyncMock, kwargs, error: str
) -> None:
    """Each failure shows its own message, and the user can fix it and retry."""
    aioclient_mock.get(CURRENT, **kwargs)
    result = await start(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    aioclient_mock.clear_requests()
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_login_token(
    hass: HomeAssistant, aioclient_mock, mock_setup_entry: AsyncMock
) -> None:
    """A login token is turned away before any request is made."""
    result = await start(hass, {**USER_INPUT, CONF_API_KEY: "eyJhbGciOiJIUzI1NiJ9.x.y"})
    assert result["errors"] == {CONF_API_KEY: "not_api_key"}
    assert aioclient_mock.call_count == 0


async def test_user_flow_invalid_url(hass: HomeAssistant, mock_setup_entry: AsyncMock) -> None:
    """A URL without a host is rejected before any request is made."""
    result = await start(hass, {**USER_INPUT, CONF_URL: "ftp://nope"})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_URL: "invalid_url"}


async def test_user_flow_unknown_error(
    hass: HomeAssistant, mock_setup_entry: AsyncMock, monkeypatch
) -> None:
    """An unexpected exception is shown as 'unknown' instead of crashing the flow."""
    monkeypatch.setattr(
        "custom_components.checkmate.api.CheckmateClient.async_get_key_info",
        AsyncMock(side_effect=RuntimeError("boom")),
    )
    result = await start(hass)
    assert result["errors"] == {"base": "unknown"}


async def test_already_configured(
    hass: HomeAssistant, aioclient_mock, config_entry: MockConfigEntry, mock_setup_entry: AsyncMock
) -> None:
    """The same team can't be added twice, even under another address."""
    config_entry.add_to_hass(hass)
    lan = "http://192.168.1.10:52345"
    aioclient_mock.get(f"{lan}/api/v1/api-keys/current", json=envelope(KEY_INFO))
    result = await start(hass, {**USER_INPUT, CONF_URL: lan})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(
    hass: HomeAssistant, aioclient_mock, config_entry: MockConfigEntry, mock_setup_entry: AsyncMock
) -> None:
    """A rejected key can be replaced without removing the integration."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    aioclient_mock.get(CURRENT, status=401)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "ckm_CCCCCCCCCCCC_wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    aioclient_mock.clear_requests()
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: NEW_KEY}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_API_KEY] == NEW_KEY


async def test_reauth_other_team(
    hass: HomeAssistant, aioclient_mock, config_entry: MockConfigEntry, mock_setup_entry: AsyncMock
) -> None:
    """A key from another team is refused, so monitors are never swapped silently."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    mock_api(aioclient_mock, key_info={**KEY_INFO, "teamId": "another-team"})

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: NEW_KEY}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_team"
    assert config_entry.data[CONF_API_KEY] == API_KEY
