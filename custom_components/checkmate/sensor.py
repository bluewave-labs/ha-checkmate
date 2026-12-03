"""Sensors for Checkmate monitors: status, response time, uptime."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import CheckmateMonitor
from .const import MONITOR_STATUSES
from .coordinator import CheckmateConfigEntry
from .entity import CheckmateEntity, add_new_monitors

# Coordinator-based: Home Assistant does not need to limit parallel updates.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class CheckmateSensorEntityDescription(SensorEntityDescription):
    """Describes a Checkmate sensor."""

    value_fn: Callable[[CheckmateMonitor], str | float | None]


SENSORS: tuple[CheckmateSensorEntityDescription, ...] = (
    CheckmateSensorEntityDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=MONITOR_STATUSES,
        value_fn=lambda m: m.status if m.status in MONITOR_STATUSES else None,
    ),
    CheckmateSensorEntityDescription(
        key="response_time",
        translation_key="response_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda m: m.response_time,
    ),
    CheckmateSensorEntityDescription(
        key="uptime",
        translation_key="uptime",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda m: m.uptime,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CheckmateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for every monitor, now and as monitors are added."""
    coordinator = entry.runtime_data
    entry.async_on_unload(
        add_new_monitors(
            coordinator,
            lambda monitor: [
                CheckmateSensor(coordinator, description, monitor) for description in SENSORS
            ],
            async_add_entities,
        )
    )


class CheckmateSensor(CheckmateEntity, SensorEntity):
    """A sensor of one Checkmate monitor."""

    entity_description: CheckmateSensorEntityDescription

    @property
    def native_value(self) -> str | float | None:
        """The current value."""
        return self.entity_description.value_fn(self.monitor)
