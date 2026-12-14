"""Shared fixtures for the Salus EV Charger tests.

No test talks to AWS: SalusApiClient is replaced by a MagicMock wherever the
integration builds one, and its methods return the canned shadow below.
"""
from __future__ import annotations

import copy
import io
import json
from collections.abc import Generator
from unittest.mock import MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.salus_ev_charger.const import (
    CONF_REFRESH_TOKEN,
    CONF_THING_NAME,
    DOMAIN,
)

pytest_plugins = "pytest_homeassistant_custom_component"

EMAIL = "user@example.com"
THING_NAME = "SALV7TU01-TEST000001"
REFRESH_TOKEN = "refresh-token-1"

# Shaped like a real reported shadow (values made up).
PROPERTIES = {
    "ep0:sCharger:MeterValues": {
        "connector_1": {
            "Power": 7200,
            "Energy": 123456,
            "ChargerCurrentConsumption": 31.2,
            "HouseholdCurrentConsumption": 0,
        }
    },
    "ep0:sCharger:ChargingStatus": {"connector_1": "Charging"},
    "ep0:sCharger:Availability": {"connector_1": "Operative"},
    "ep0:sCharger:ChargingOn": {"connector_1": 1},
    "ep0:sCharger:OffPeakScheduleOn": {"connector_1": 0},
    "ep0:sCharger:IsLocked": {"connector_1": "Unlocked"},
    "ep0:sCharger:StaticLoadManagement": 16,
    "ep0:sCharger:MaxChargingCurrentSupported": 32,
    "ep0:sCharger:ErrorCode": "NoError",
    "ep0:sCharger:ErrorInfo": "",
    "ep0:sCharger:SoftwareVersion": "2.2.4",
    "ep0:sCharger:LoadCurtailmentStatus": 0,
    "ep0:sCharger:TransactionId": {"connector_1": 42},
    "ep0:sCharger:OTAStatus_d": "Idle",
    "ep0:sCharger:ErrorMsg": "",
    "ep0:sCharger:SectionStartDateTime": {"connector_1": "2026-11-27T19:56:12.000Z"},
    "ep0:sCharger:SectionEndDateTime": {"connector_1": ""},
    "ep0:sCharger:ModelIdentifier": "SALV7TU01",
    "ep0:sCharger:SerialNumber": "202507SALV7TU01TEST0001",
    "ep0:sCharger:NFCCards": [],
    "ep0:sCharger:IsPlugAndCharge": 1,
    "ep0:sCharger:IsRandomisedDelay": 0,
}


def make_shadow(properties: dict | None = None) -> dict:
    """A raw shadow document wrapping the given reported properties."""
    props = copy.deepcopy(PROPERTIES if properties is None else properties)
    return {"state": {"reported": {"000000000003": {"properties": props}}}}


def make_shadow_payload(properties: dict | None = None) -> dict:
    """What boto3's iot-data get_thing_shadow returns."""
    return {"payload": io.BytesIO(json.dumps(make_shadow(properties)).encode())}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/salus_ev_charger."""
    yield


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A config entry as created by a successful login."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"Salus EV Charger ({THING_NAME})",
        unique_id=THING_NAME,
        data={
            "email": EMAIL,
            CONF_REFRESH_TOKEN: REFRESH_TOKEN,
            CONF_THING_NAME: THING_NAME,
        },
    )


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """The SalusApiClient the coordinator builds, returning PROPERTIES."""
    with patch(
        "custom_components.salus_ev_charger.coordinator.SalusApiClient", autospec=True
    ) as cls:
        client = cls.return_value
        client.refresh_token = REFRESH_TOKEN
        client.get_shadow.side_effect = lambda: make_shadow()
        yield client


@pytest.fixture
def mock_flow_client() -> Generator[MagicMock]:
    """The SalusApiClient the config flow builds."""
    with patch(
        "custom_components.salus_ev_charger.config_flow.SalusApiClient", autospec=True
    ) as cls:
        client = cls.return_value
        client.refresh_token = REFRESH_TOKEN
        client.get_thing_name.return_value = THING_NAME
        yield client


@pytest.fixture
def mock_setup_entry() -> Generator[MagicMock]:
    """Stop config-flow tests from setting the entry up for real."""
    with patch(
        "custom_components.salus_ev_charger.async_setup_entry", return_value=True
    ) as mock:
        yield mock


@pytest.fixture
async def setup_integration(hass, config_entry, mock_client) -> MockConfigEntry:
    """Add the config entry and set it up with the mocked client."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
