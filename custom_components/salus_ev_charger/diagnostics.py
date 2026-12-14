"""Diagnostics download for the Salus EV Charger integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant

from .const import CONF_REFRESH_TOKEN, CONF_THING_NAME, DOMAIN

TO_REDACT_ENTRY = {CONF_EMAIL, CONF_REFRESH_TOKEN, CONF_THING_NAME, "title", "unique_id"}

# Identifiers and card numbers. The integration only keeps the reported
# properties, never the desired state (where Salus's debug commands, with
# one-time tokens, can sit), but redact those keys too in case that changes.
TO_REDACT_PROPERTIES = {
    "ep0:sCharger:SerialNumber",
    "ep0:sCharger:ChargingStationID",
    "ep0:sCharger:NFCCards",
    "ep0:sCharger:OffPeakScheduleID",
    "ep_0:sDebug:SetDebugExecuteCommand_d",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return redacted entry data and the latest reported shadow properties."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT_ENTRY),
        "last_update_success": coordinator.last_update_success,
        "properties": async_redact_data(coordinator.data or {}, TO_REDACT_PROPERTIES),
    }
