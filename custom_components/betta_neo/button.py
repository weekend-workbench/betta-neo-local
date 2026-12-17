"""Start, pause, and stop using confirmed status readback."""

from homeassistant.components.button import ButtonEntity
from homeassistant.helpers import entity_registry as er

from .const import CONF_DEVICE_ID
from .entity import BettaEntity
from .lan import DIRECTIONS


async def async_setup_entry(hass, entry, async_add_entities):
    # 0.3.0 replaced the bounded nudge buttons with the remote drive select.
    registry = er.async_get(hass)
    for direction in DIRECTIONS:
        unique_id = f"{entry.data[CONF_DEVICE_ID]}_nudge_{direction}"
        if entity_id := registry.async_get_entity_id("button", entry.domain, unique_id):
            registry.async_remove(entity_id)
    async_add_entities(
        BettaControlButton(entry.runtime_data, value, name)
        for value, name in [("running", "Start"), ("paused", "Pause"), ("stop", "Stop")]
    )


class BettaControlButton(BettaEntity, ButtonEntity):
    def __init__(self, coordinator, value, name):
        super().__init__(coordinator, f"control_{value}")
        self.value = value
        self._attr_name = name

    async def async_press(self):
        if self.value == "stop":
            await self.coordinator.async_stop()
        else:
            await self.coordinator.async_set_dp("123", self.value)
