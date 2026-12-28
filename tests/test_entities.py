"""Tests for the sensor, switch, number and lock entities."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import (
    ATTR_ENTITY_ID,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.salus_ev_charger.const import DOMAIN

from .conftest import PROPERTIES, THING_NAME, make_shadow


def _entity_id(hass, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, "salus_ev_charger", f"{THING_NAME}_{key}"
    )
    assert entity_id, f"no {platform} entity for {key}"
    return entity_id


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("power", "7200"),
        ("energy", "123456"),
        ("charger_current", "31.2"),
        ("household_current", "0"),
        ("charging_status", "Charging"),
        ("availability", "Operative"),
        ("error_code", "NoError"),
        ("software_version", "2.2.4"),
        ("max_charging_current_supported", "32"),
        ("load_curtailment_status", "0"),
        ("transaction_id", "42"),
        ("ota_status", "Idle"),
        ("session_start", "2026-11-27T19:56:12+00:00"),
    ],
)
async def test_sensor_states(hass, setup_integration, key, expected) -> None:
    state = hass.states.get(_entity_id(hass, "sensor", key))
    assert state.state == expected


async def test_voltage_sensor_disabled_by_default(hass, setup_integration) -> None:
    entry = er.async_get(hass).async_get(_entity_id(hass, "sensor", "voltage"))
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_all_entities_share_one_device(hass, setup_integration) -> None:
    entries = er.async_entries_for_config_entry(
        er.async_get(hass), setup_integration.entry_id
    )
    assert len(entries) == 17 + 4 + 1 + 1  # sensors (incl. voltage) + switches + number + lock
    assert len({e.device_id for e in entries}) == 1

    device = dr.async_get(hass).async_get(entries[0].device_id)
    assert (DOMAIN, THING_NAME) in device.identifiers
    assert device.manufacturer == "Salus"
    assert device.model == "SALV7TU01"
    assert device.serial_number == "202507SALV7TU01TEST0001"
    assert device.sw_version == "2.2.4"


async def test_renamed_entities(hass, setup_integration) -> None:
    """Names follow the Salus app; entity IDs keep their original keys."""
    energy = hass.states.get(_entity_id(hass, "sensor", "energy"))
    assert energy.attributes["friendly_name"] == "Salus EV Charger Session Energy"
    number = hass.states.get(_entity_id(hass, "number", "max_charging_current"))
    assert number.attributes["friendly_name"] == "Salus EV Charger Static Load Management"


async def test_session_duration_running(
    hass, config_entry, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    # Same moment as the app showing "404h 38m".
    freezer.move_to(datetime(2026, 12, 14, 16, 34, 12, tzinfo=timezone.utc))
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(_entity_id(hass, "sensor", "session_duration"))
    assert state.attributes["unit_of_measurement"] == "h"
    assert float(state.state) == pytest.approx(404 + 38 / 60, abs=0.05)


async def test_session_duration_finished(hass, config_entry, mock_client) -> None:
    props = {
        **PROPERTIES,
        "ep0:sCharger:SectionEndDateTime": {"connector_1": "2026-11-27T21:26:12.000Z"},
    }
    mock_client.get_shadow.side_effect = lambda: make_shadow(props)
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(_entity_id(hass, "sensor", "session_duration"))
    assert float(state.state) == 1.5


async def test_switch_states(hass, setup_integration) -> None:
    assert hass.states.get(_entity_id(hass, "switch", "charging_on")).state == STATE_ON
    assert (
        hass.states.get(_entity_id(hass, "switch", "off_peak_schedule_on")).state
        == STATE_OFF
    )
    assert hass.states.get(_entity_id(hass, "switch", "plug_and_charge")).state == STATE_ON
    assert (
        hass.states.get(_entity_id(hass, "switch", "randomised_delay")).state == STATE_OFF
    )


@pytest.mark.parametrize(
    ("key", "service", "expected"),
    [
        ("charging_on", "turn_off", {"ep0:sCharger:SetChargingOn": {"connector_1": 0}}),
        ("charging_on", "turn_on", {"ep0:sCharger:SetChargingOn": {"connector_1": 1}}),
        (
            "off_peak_schedule_on",
            "turn_on",
            {"ep0:sCharger:SetOffPeakScheduleOn": {"connector_1": 1}},
        ),
        ("plug_and_charge", "turn_off", {"ep0:sCharger:SetIsPlugAndCharge": 0}),
        ("randomised_delay", "turn_on", {"ep0:sCharger:SetIsRandomisedDelay": 1}),
    ],
)
async def test_switch_writes(
    hass, setup_integration, mock_client, key, service, expected
) -> None:
    await hass.services.async_call(
        "switch",
        service,
        {ATTR_ENTITY_ID: _entity_id(hass, "switch", key)},
        blocking=True,
    )
    mock_client.update_shadow.assert_called_once_with(expected)


async def test_max_current_number(hass, setup_integration, mock_client) -> None:
    entity_id = _entity_id(hass, "number", "max_charging_current")
    state = hass.states.get(entity_id)
    assert float(state.state) == 16
    assert state.attributes["min"] == 6
    assert state.attributes["max"] == 32

    await hass.services.async_call(
        "number",
        "set_value",
        {ATTR_ENTITY_ID: entity_id, "value": 10},
        blocking=True,
    )
    mock_client.update_shadow.assert_called_once_with(
        {"ep0:sCharger:SetStaticLoadManagement": 10}
    )


async def test_lock_unavailable_while_car_connected(hass, setup_integration) -> None:
    # The fixture's status is "Charging".
    entity_id = _entity_id(hass, "lock", "charger_lock")
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


async def test_lock_unavailable_when_faulted(hass, config_entry, mock_client) -> None:
    entity_id = await _setup_with_status(hass, config_entry, mock_client, "Faulted")
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


async def _setup_with_status(hass, config_entry, mock_client, status: str) -> str:
    props = {**PROPERTIES, "ep0:sCharger:ChargingStatus": {"connector_1": status}}
    mock_client.get_shadow.side_effect = lambda: make_shadow(props)
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return _entity_id(hass, "lock", "charger_lock")


async def test_lock(hass, config_entry, mock_client) -> None:
    """Locking takes the charger out of service, as the Salus app does."""
    entity_id = await _setup_with_status(hass, config_entry, mock_client, "Available")
    assert hass.states.get(entity_id).state == "unlocked"

    await hass.services.async_call(
        "lock", "lock", {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    mock_client.update_shadow.assert_called_once_with(
        {"ep0:sCharger:SetAvailability": {"connector_1": "Unavailable"}}
    )


async def test_unlock(hass, config_entry, mock_client) -> None:
    """A locked charger reports "Unavailable" and can still be unlocked."""
    entity_id = await _setup_with_status(hass, config_entry, mock_client, "Unavailable")
    assert hass.states.get(entity_id).state == "locked"

    await hass.services.async_call(
        "lock", "unlock", {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    mock_client.update_shadow.assert_called_once_with(
        {"ep0:sCharger:SetAvailability": {"connector_1": "Available"}}
    )


async def test_missing_values_are_unknown(hass, config_entry, mock_client) -> None:
    mock_client.get_shadow.side_effect = lambda: {"state": {"reported": {}}}
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(_entity_id(hass, "sensor", "power")).state == STATE_UNKNOWN
    assert (
        hass.states.get(_entity_id(hass, "number", "max_charging_current")).state
        == STATE_UNKNOWN
    )
    assert (
        hass.states.get(_entity_id(hass, "switch", "off_peak_schedule_on")).state
        == STATE_UNKNOWN
    )
    assert (
        hass.states.get(_entity_id(hass, "sensor", "session_duration")).state
        == STATE_UNKNOWN
    )
