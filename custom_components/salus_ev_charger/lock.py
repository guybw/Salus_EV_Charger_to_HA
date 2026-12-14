"""Lock entity (charger lock) for the Salus EV Charger integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import SalusDataUpdateCoordinator
from .entity import SalusEntity
from .shadow_helpers import connector

# The Salus app's "lock" takes the charger out of service (OCPP availability),
# it doesn't lock the cable. Observed app writes: lock sends
# SetAvailability {"connector_1": "Unavailable"} (status becomes "Unavailable"),
# unlock sends {"connector_1": "Available"} (status back to "Available").
# ep0:sCharger:IsLocked never changed, so it isn't used.
DESIRED_PROPERTY = "ep0:sCharger:SetAvailability"
STATUS_PROPERTY = "ep0:sCharger:ChargingStatus"
LOCKED = "Unavailable"
UNLOCKED = "Available"
# The app greys the lock out while a car is plugged in (Preparing, Charging,
# SuspendedEV, Finishing, ...). Only offer it in the two idle states.
LOCKABLE_STATUSES = {LOCKED, UNLOCKED}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the charger lock entity from a config entry."""
    coordinator: SalusDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SalusChargerLock(coordinator, entry)])


class SalusChargerLock(SalusEntity, LockEntity):
    """Locks/unlocks the charger. Unavailable while a car is plugged in."""

    _attr_name = "Charger Lock"

    def __init__(self, coordinator: SalusDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "charger_lock")

    @property
    def _status(self) -> Any:
        return connector(self.properties, STATUS_PROPERTY)

    @property
    def available(self) -> bool:
        return super().available and self._status in LOCKABLE_STATUSES

    @property
    def is_locked(self) -> bool | None:
        status = self._status
        if status not in LOCKABLE_STATUSES:
            return None
        return status == LOCKED

    async def async_lock(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_desired({DESIRED_PROPERTY: {"connector_1": LOCKED}})

    async def async_unlock(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_desired({DESIRED_PROPERTY: {"connector_1": UNLOCKED}})
