"""Number entities for the Salus EV Charger integration."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfElectricCurrent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MIN_CHARGING_CURRENT
from .coordinator import SalusDataUpdateCoordinator
from .entity import SalusEntity
from .shadow_helpers import flat

# Shown as "Static load management" in the Salus app. The key keeps its
# original name so existing entity IDs don't change.
MAX_CURRENT_DESCRIPTION = NumberEntityDescription(
    key="max_charging_current",
    translation_key="max_charging_current",
    name="Static Load Management",
    native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    native_min_value=MIN_CHARGING_CURRENT,
    native_step=1,
    mode=NumberMode.SLIDER,
)

# Confirmed format from an observed shadow write: flat integer, not
# connector-scoped (unlike ChargingOn/OffPeakScheduleOn).
DESIRED_PROPERTY = "ep0:sCharger:SetStaticLoadManagement"
REPORTED_PROPERTY = "ep0:sCharger:StaticLoadManagement"
MAX_SUPPORTED_PROPERTY = "ep0:sCharger:MaxChargingCurrentSupported"
FALLBACK_MAX_CURRENT = 32


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the max charging current number entity from a config entry."""
    coordinator: SalusDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SalusMaxCurrentNumber(coordinator, entry)])


class SalusMaxCurrentNumber(SalusEntity, NumberEntity):
    """Controls the charger's static load management max current."""

    entity_description = MAX_CURRENT_DESCRIPTION

    def __init__(self, coordinator: SalusDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, MAX_CURRENT_DESCRIPTION.key)

    @property
    def native_max_value(self) -> float:
        supported = flat(self.properties, MAX_SUPPORTED_PROPERTY)
        return float(supported) if supported else FALLBACK_MAX_CURRENT

    @property
    def native_value(self) -> float | None:
        value = flat(self.properties, REPORTED_PROPERTY)
        return float(value) if value is not None else None

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_desired({DESIRED_PROPERTY: int(value)})
