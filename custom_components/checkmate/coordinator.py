"""Polls Checkmate for the state of every monitor."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    CheckmateAuthError,
    CheckmateClient,
    CheckmateError,
    CheckmateMonitor,
)
from .const import DOMAIN, LOGGER, SCAN_INTERVAL

type CheckmateConfigEntry = ConfigEntry[CheckmateDataUpdateCoordinator]


class CheckmateDataUpdateCoordinator(DataUpdateCoordinator[dict[str, CheckmateMonitor]]):
    """Fetches all monitors in one refresh."""

    config_entry: CheckmateConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: CheckmateConfigEntry,
        client: CheckmateClient,
    ) -> None:
        super().__init__(
            hass,
            LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, CheckmateMonitor]:
        try:
            return await self.client.async_get_monitors()
        except CheckmateAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except CheckmateError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
