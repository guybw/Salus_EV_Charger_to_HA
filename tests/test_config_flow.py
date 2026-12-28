"""Tests for the config, reauth and options flows."""
from __future__ import annotations

from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_SCAN_INTERVAL
from homeassistant.data_entry_flow import FlowResultType

from custom_components.salus_ev_charger.api import SalusApiError
from custom_components.salus_ev_charger.const import (
    CONF_REFRESH_TOKEN,
    CONF_THING_NAME,
    DOMAIN,
)

from .conftest import EMAIL, REFRESH_TOKEN, THING_NAME


async def _start_user_flow(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return result


async def test_user_flow_success(hass, mock_flow_client, mock_setup_entry) -> None:
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "pw"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"Salus EV Charger ({THING_NAME})"
    assert result["data"] == {
        CONF_EMAIL: EMAIL,
        CONF_REFRESH_TOKEN: REFRESH_TOKEN,
        CONF_THING_NAME: THING_NAME,
    }
    assert result["result"].unique_id == THING_NAME
    # The password is used to log in, never stored.
    mock_flow_client.login.assert_called_once_with("pw")
    assert CONF_PASSWORD not in result["data"]


async def test_user_flow_invalid_auth_then_recover(
    hass, mock_flow_client, mock_setup_entry
) -> None:
    mock_flow_client.login.side_effect = SalusApiError("bad password")
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    mock_flow_client.login.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "pw"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_unexpected_error(hass, mock_flow_client, mock_setup_entry) -> None:
    mock_flow_client.get_thing_name.side_effect = RuntimeError("boom")
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "pw"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}


async def test_user_flow_already_configured(
    hass, config_entry, mock_flow_client, mock_setup_entry
) -> None:
    config_entry.add_to_hass(hass)
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "pw"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_flow(hass, config_entry, mock_flow_client, mock_setup_entry) -> None:
    config_entry.add_to_hass(hass)
    mock_flow_client.refresh_token = "new-token"

    result = await config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["description_placeholders"]["email"] == EMAIL

    mock_flow_client.login.side_effect = SalusApiError("bad password")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_flow_client.login.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new-pw"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_REFRESH_TOKEN] == "new-token"
    assert config_entry.data[CONF_THING_NAME] == THING_NAME


async def test_options_flow(hass, setup_integration) -> None:
    entry = setup_integration
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 120}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_SCAN_INTERVAL: 120}
    # The entry reloads with the new interval.
    coordinator = hass.data[DOMAIN][entry.entry_id]
    assert coordinator.update_interval.total_seconds() == 120


def test_password_fields_are_secret() -> None:
    """Both password fields use a password selector, so the UI masks them."""
    from homeassistant.helpers import selector

    from custom_components.salus_ev_charger.config_flow import (
        STEP_REAUTH_DATA_SCHEMA,
        STEP_USER_DATA_SCHEMA,
    )

    for schema in (STEP_USER_DATA_SCHEMA, STEP_REAUTH_DATA_SCHEMA):
        field = next(v for k, v in schema.schema.items() if k == CONF_PASSWORD)
        assert isinstance(field, selector.TextSelector)
        assert field.config["type"] == selector.TextSelectorType.PASSWORD
