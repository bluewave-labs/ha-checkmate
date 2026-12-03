"""Base entity for Checkmate monitors."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import CheckmateMonitor
from .const import DOMAIN
from .coordinator import CheckmateDataUpdateCoordinator


class CheckmateEntity(CoordinatorEntity[CheckmateDataUpdateCoordinator]):
    """One entity of one monitor. Each monitor is a device."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CheckmateDataUpdateCoordinator,
        description: EntityDescription,
        monitor: CheckmateMonitor,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self.monitor_id = monitor.id
        self._attr_unique_id = f"{monitor.id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, monitor.id)},
            name=monitor.name,
            manufacturer="Checkmate",
            model=monitor.type or None,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.client.monitor_page_url(monitor),
        )

    @property
    def monitor(self) -> CheckmateMonitor:
        """Current data of this entity's monitor."""
        return self.coordinator.data[self.monitor_id]

    @property
    def available(self) -> bool:
        """Unavailable once the monitor is deleted in Checkmate."""
        return super().available and self.monitor_id in self.coordinator.data


@callback
def add_new_monitors(
    coordinator: CheckmateDataUpdateCoordinator,
    create: Callable[[CheckmateMonitor], list],
    async_add_entities: Callable[[list], None],
) -> Callable[[], None]:
    """Add entities for every monitor now, and for monitors created later.

    Returns the listener remover; the caller registers it with the config entry.
    """
    known: set[str] = set()

    @callback
    def _check() -> None:
        new = [m for m_id, m in coordinator.data.items() if m_id not in known]
        if not new:
            return
        known.update(m.id for m in new)
        async_add_entities([entity for monitor in new for entity in create(monitor)])

    _check()
    return coordinator.async_add_listener(_check)
