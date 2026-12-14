"""Tests for setup, unload and the coordinator's error handling."""
from __future__ import annotations

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState

from custom_components.salus_ev_charger.api import SalusApiError, SalusAuthExpired
from custom_components.salus_ev_charger.const import CONF_REFRESH_TOKEN, DOMAIN


async def test_setup_and_unload(hass, setup_integration) -> None:
    entry = setup_integration
    assert entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert entry.entry_id not in hass.data[DOMAIN]


async def test_setup_retries_on_api_error(hass, config_entry, mock_client) -> None:
    mock_client.get_shadow.side_effect = SalusApiError("timeout")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_expired_login_starts_reauth(hass, config_entry, mock_client) -> None:
    mock_client.get_shadow.side_effect = SalusAuthExpired("revoked")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert len(flows) == 1
    assert flows[0]["context"]["source"] == SOURCE_REAUTH
    assert flows[0]["context"]["entry_id"] == config_entry.entry_id


async def test_rotated_refresh_token_is_saved(hass, config_entry, mock_client) -> None:
    mock_client.refresh_token = "rotated-token"
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.data[CONF_REFRESH_TOKEN] == "rotated-token"
