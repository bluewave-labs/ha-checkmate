"""Tests for setup, entities and refreshes."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.checkmate.const import DOMAIN, SCAN_INTERVAL

from .conftest import API, MONITORS, WITH_CHECKS, mock_api, monitor


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_entities(hass: HomeAssistant, aioclient_mock, config_entry: MockConfigEntry) -> None:
    """Each monitor becomes a device with four entities."""
    mock_api(aioclient_mock)
    await setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    assert hass.states.get("sensor.home_page_status").state == "up"
    assert hass.states.get("sensor.home_page_response_time").state == "120"
    assert hass.states.get("sensor.home_page_uptime").state == "99.88"
    assert hass.states.get("binary_sensor.home_page_connectivity").state == STATE_ON

    assert hass.states.get("sensor.nas_status").state == "down"
    assert hass.states.get("binary_sensor.nas_connectivity").state == STATE_OFF

    # A paused monitor is neither up nor down.
    assert hass.states.get("sensor.backups_status").state == "paused"
    assert hass.states.get("binary_sensor.backups_connectivity").state == STATE_UNKNOWN
    assert hass.states.get("sensor.backups_uptime").state == STATE_UNKNOWN

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, "m1"), config_entry.entry_id
    )
    assert device.name == "Home page"
    assert device.manufacturer == "Checkmate"
    assert device.configuration_url == "https://checkmate.example.com/uptime/m1"


async def test_new_and_deleted_monitors(
    hass: HomeAssistant,
    aioclient_mock,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Monitors created in Checkmate appear; deleted ones become unavailable."""
    mock_api(aioclient_mock)
    await setup(hass, config_entry)

    aioclient_mock.clear_requests()
    mock_api(
        aioclient_mock,
        monitors=[*MONITORS[1:], monitor("m4", "Router")],
        with_checks={**WITH_CHECKS, "count": 2, "monitors": WITH_CHECKS["monitors"][1:]},
    )
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.router_status").state == "up"
    assert hass.states.get("sensor.home_page_status").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.nas_status").state == "down"


async def test_unreachable_during_refresh(
    hass: HomeAssistant,
    aioclient_mock,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """When Checkmate can't be reached, entities go unavailable, then recover."""
    mock_api(aioclient_mock)
    await setup(hass, config_entry)

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API}/monitors/team", status=502)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.home_page_status").state == STATE_UNAVAILABLE

    aioclient_mock.clear_requests()
    mock_api(aioclient_mock)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.home_page_status").state == "up"


async def test_setup_retries_when_unreachable(
    hass: HomeAssistant, aioclient_mock, config_entry: MockConfigEntry
) -> None:
    """An unreachable instance at startup is retried later."""
    aioclient_mock.get(f"{API}/monitors/team", status=503)
    await setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_rejected_key_starts_reauth(
    hass: HomeAssistant, aioclient_mock, config_entry: MockConfigEntry
) -> None:
    """A rejected key stops setup and asks the user for a new one."""
    aioclient_mock.get(f"{API}/monitors/team", status=401)
    await setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]


async def test_unload(hass: HomeAssistant, aioclient_mock, config_entry: MockConfigEntry) -> None:
    """The entry unloads cleanly."""
    mock_api(aioclient_mock)
    await setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
