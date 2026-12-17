"""Operating mode, plus the app's Remote Control drive and held turns."""

import voluptuous as vol
from homeassistant.components.select import SelectEntity
from homeassistant.helpers import entity_platform

from .entity import BettaEntity
from .lan import CONTROLS, DRIVE

REMOTE_FEATURE = 1


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [BettaModeSelect(entry.runtime_data), BettaRemoteSelect(entry.runtime_data)]
    )
    entity_platform.async_get_current_platform().async_register_entity_service(
        "turn",
        {
            vol.Required("direction"): vol.In(["left", "right", "stop"]),
            vol.Optional("resend", default=True): bool,
        },
        "async_turn",
        required_features=[REMOTE_FEATURE],
    )


class BettaModeSelect(BettaEntity, SelectEntity):
    _attr_name = "Operating mode"

    def __init__(self, coordinator):
        super().__init__(coordinator, "122")
        self._attr_options = list(CONTROLS["122"])

    @property
    def current_option(self):
        return self.coordinator.data.get("122")

    async def async_select_option(self, option):
        await self.coordinator.async_set_dp("122", option)


class BettaRemoteSelect(BettaEntity, SelectEntity):
    """Forward/backward stay on until Stop or the drive time limit."""

    _attr_name = "Remote drive"
    _attr_icon = "mdi:gamepad-variant"
    _attr_supported_features = REMOTE_FEATURE

    def __init__(self, coordinator):
        super().__init__(coordinator, "remote_drive")
        self._attr_options = list(DRIVE)

    @property
    def current_option(self):
        return self.coordinator.driving

    @property
    def extra_state_attributes(self):
        return {
            "turning": self.coordinator.turning,
            "drive_time_limit": self.coordinator.drive_limit,
        }

    async def async_select_option(self, option):
        await self.coordinator.async_drive(option)

    async def async_turn(self, direction, resend=True):
        await self.coordinator.async_turn(direction, resend=resend)
