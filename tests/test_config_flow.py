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

from .conftest import API, API_KEY, BASE_URL, mock_api

USER_INPUT = {CONF_URL: "checkmate.example.com/", CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}


async def test_user_flow(hass: HomeAssistant, aioclient_mock, mock_setup_entry: AsyncMock) -> None:
    """A working URL and key create an entry with the normalized URL."""
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "checkmate.example.com"
    assert result["data"] == {CONF_URL: BASE_URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
    assert result["result"].unique_id == BASE_URL
    assert len(mock_setup_entry.mock_calls) == 1


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"status": 401}, "invalid_auth"),
        ({"status": 500}, "cannot_connect"),
        ({"exc": aiohttp.ClientError()}, "cannot_connect"),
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
    aioclient_mock.get(f"{API}/monitors/team", **kwargs)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    aioclient_mock.clear_requests()
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_invalid_url(hass: HomeAssistant, mock_setup_entry: AsyncMock) -> None:
    """A URL without a host is rejected before any request is made."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_URL: "ftp://nope"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_URL: "invalid_url"}


async def test_user_flow_unknown_error(
    hass: HomeAssistant, mock_setup_entry: AsyncMock, monkeypatch
) -> None:
    """An unexpected exception is shown as 'unknown' instead of crashing the flow."""
    monkeypatch.setattr(
        "custom_components.checkmate.api.CheckmateClient.async_get_monitors",
        AsyncMock(side_effect=RuntimeError("boom")),
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["errors"] == {"base": "unknown"}


async def test_already_configured(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_setup_entry: AsyncMock
) -> None:
    """The same instance can't be added twice, however the URL is typed."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_URL: f"{BASE_URL}/api/v1"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(
    hass: HomeAssistant, aioclient_mock, config_entry: MockConfigEntry, mock_setup_entry: AsyncMock
) -> None:
    """A rejected key can be replaced without removing the integration."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    aioclient_mock.get(f"{API}/monitors/team", status=401)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "still-wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    aioclient_mock.clear_requests()
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "new-key"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_API_KEY] == "new-key"
