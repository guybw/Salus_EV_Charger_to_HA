"""Tests for the diagnostics download."""
from __future__ import annotations

import json

from custom_components.salus_ev_charger.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import EMAIL, REFRESH_TOKEN, THING_NAME


async def test_diagnostics_are_redacted(hass, setup_integration) -> None:
    result = await async_get_config_entry_diagnostics(hass, setup_integration)
    dumped = json.dumps(result, default=str)

    for secret in (EMAIL, REFRESH_TOKEN, THING_NAME, "202507SALV7TU01TEST0001"):
        assert secret not in dumped

    props = result["properties"]
    assert props["ep0:sCharger:SoftwareVersion"] == "2.2.4"
    assert props["ep0:sCharger:SerialNumber"] == "**REDACTED**"
    assert result["last_update_success"] is True
