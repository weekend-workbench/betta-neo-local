"""Diagnostics exclude connection credentials and identity/location data points."""

from .lan import PRIVATE_DPS


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    return {
        "protocol": "3.4",
        "last_update_success": coordinator.last_update_success,
        "dps": {
            k: v for k, v in (coordinator.data or {}).items() if k not in PRIVATE_DPS
        },
    }
