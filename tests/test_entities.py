"""Tests for the sensor, switch, number and lock entities."""
from __future__ import annotations

import pytest
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er

from .conftest import THING_NAME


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
    assert len(entries) == 14 + 2 + 1 + 1  # sensors (incl. voltage) + switches + number + lock
    assert len({e.device_id for e in entries}) == 1


async def test_switch_states(hass, setup_integration) -> None:
    assert hass.states.get(_entity_id(hass, "switch", "charging_on")).state == STATE_ON
    assert (
        hass.states.get(_entity_id(hass, "switch", "off_peak_schedule_on")).state
        == STATE_OFF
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


async def test_lock(hass, setup_integration, mock_client) -> None:
    entity_id = _entity_id(hass, "lock", "charger_lock")
    assert hass.states.get(entity_id).state == "unlocked"

    await hass.services.async_call(
        "lock", "lock", {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    mock_client.update_shadow.assert_called_once_with(
        {"ep0:sCharger:SetIsLocked": {"connector_1": "Locked"}}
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
    assert hass.states.get(_entity_id(hass, "lock", "charger_lock")).state == STATE_UNKNOWN
