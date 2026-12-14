"""Base entity for the Salus EV Charger integration."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_THING_NAME, DOMAIN
from .coordinator import SalusDataUpdateCoordinator
from .shadow_helpers import flat


class SalusEntity(CoordinatorEntity[SalusDataUpdateCoordinator]):
    """Ties every entity to the one charger device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SalusDataUpdateCoordinator, entry: ConfigEntry, key: str
    ) -> None:
        super().__init__(coordinator)
        thing_name = entry.data[CONF_THING_NAME]
        properties = coordinator.data or {}
        self._attr_unique_id = f"{thing_name}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, thing_name)},
            name="Salus EV Charger",
            manufacturer="Salus",
            model=flat(properties, "ep0:sCharger:ModelIdentifier"),
            serial_number=flat(properties, "ep0:sCharger:SerialNumber"),
            sw_version=flat(properties, "ep0:sCharger:SoftwareVersion"),
        )

    @property
    def properties(self) -> dict:
        """The latest reported shadow properties."""
        return self.coordinator.data or {}
