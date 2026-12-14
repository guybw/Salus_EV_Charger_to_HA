"""Switch entities for the Salus EV Charger integration."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import SalusDataUpdateCoordinator
from .entity import SalusEntity
from .shadow_helpers import connector, flat

CONNECTOR = "connector_1"


def _as_bool(value: Any) -> bool | None:
    """0/1 to off/on; a missing value stays unknown instead of reading as off."""
    if value is None or value == "":
        return None
    return bool(value)


@dataclass(frozen=True, kw_only=True)
class SalusSwitchEntityDescription(SwitchEntityDescription):
    """Switch description: how to read current state and how to write a new one."""

    is_on_fn: Callable[[dict[str, Any]], bool | None]
    desired_property: str
    # Whether the write value needs to be wrapped as {"connector_1": value}.
    # Confirmed for both switches from writes Salus's app/cloud made to the
    # shadow's desired state (e.g. SetChargingOn reset to 0 on unplug).
    connector_scoped_write: bool = True


SWITCH_DESCRIPTIONS: tuple[SalusSwitchEntityDescription, ...] = (
    SalusSwitchEntityDescription(
        key="charging_on",
        translation_key="charging_on",
        name="Charging",
        is_on_fn=lambda p: _as_bool(connector(p, "ep0:sCharger:ChargingOn")),
        desired_property="ep0:sCharger:SetChargingOn",
    ),
    SalusSwitchEntityDescription(
        key="off_peak_schedule_on",
        translation_key="off_peak_schedule_on",
        name="Off-Peak Schedule",
        is_on_fn=lambda p: _as_bool(connector(p, "ep0:sCharger:OffPeakScheduleOn")),
        desired_property="ep0:sCharger:SetOffPeakScheduleOn",
    ),
    # Flat 0/1 writes, as the Salus app sends them (seen in the desired state).
    SalusSwitchEntityDescription(
        key="plug_and_charge",
        translation_key="plug_and_charge",
        name="Plug and Charge",
        entity_category=EntityCategory.CONFIG,
        is_on_fn=lambda p: _as_bool(flat(p, "ep0:sCharger:IsPlugAndCharge")),
        desired_property="ep0:sCharger:SetIsPlugAndCharge",
        connector_scoped_write=False,
    ),
    SalusSwitchEntityDescription(
        key="randomised_delay",
        translation_key="randomised_delay",
        name="Randomised Delay",
        entity_category=EntityCategory.CONFIG,
        is_on_fn=lambda p: _as_bool(flat(p, "ep0:sCharger:IsRandomisedDelay")),
        desired_property="ep0:sCharger:SetIsRandomisedDelay",
        connector_scoped_write=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Salus EV Charger switches from a config entry."""
    coordinator: SalusDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SalusSwitch(coordinator, entry, description) for description in SWITCH_DESCRIPTIONS
    )


class SalusSwitch(SalusEntity, SwitchEntity):
    """A control switch that writes to the charger's desired shadow state."""

    entity_description: SalusSwitchEntityDescription

    def __init__(
        self,
        coordinator: SalusDataUpdateCoordinator,
        entry: ConfigEntry,
        description: SalusSwitchEntityDescription,
    ) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.is_on_fn(self.properties)

    def _desired_value(self, turn_on: bool) -> Any:
        value = 1 if turn_on else 0
        if self.entity_description.connector_scoped_write:
            return {CONNECTOR: value}
        return value

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_desired(
            {self.entity_description.desired_property: self._desired_value(True)}
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_desired(
            {self.entity_description.desired_property: self._desired_value(False)}
        )
