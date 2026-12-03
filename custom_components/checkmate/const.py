"""Constants for the Checkmate integration."""

from datetime import timedelta
import logging

DOMAIN = "checkmate"
LOGGER = logging.getLogger(__package__)

SCAN_INTERVAL = timedelta(seconds=60)

# MonitorStatuses in Checkmate's server/src/domain/monitors/monitor.type.ts
MONITOR_STATUSES = ["up", "down", "paused", "initializing", "maintenance", "breached"]
