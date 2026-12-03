"""Up/down binary sensor for Checkmate monitors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CheckmateConfigEntry
from .entity import CheckmateEntity, add_new_monitors

PARALLEL_UPDATES = 0

CONNECTIVITY = BinarySensorEntityDescription(
    key="connectivity",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
)

# "breached" means a hardware threshold was crossed: the host still answers.
REACHABLE = {"up", "breached"}
UNREACHABLE = {"down"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CheckmateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one connectivity sensor per monitor."""
    coordinator = entry.runtime_data
    entry.async_on_unload(
        add_new_monitors(
            coordinator,
            lambda monitor: [CheckmateConnectivity(coordinator, CONNECTIVITY, monitor)],
            async_add_entities,
        )
    )


class CheckmateConnectivity(CheckmateEntity, BinarySensorEntity):
    """On when the monitor is up, off when it is down.

    Unknown while the monitor is paused, initializing or in maintenance, so
    automations that trigger on "off" don't fire for a planned pause.
    """

    @property
    def is_on(self) -> bool | None:
        """Whether the monitored service is reachable."""
        status = self.monitor.status
        if status in REACHABLE:
            return True
        if status in UNREACHABLE:
            return False
        return None
