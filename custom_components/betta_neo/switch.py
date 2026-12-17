"""Enable/disable the first existing device schedule."""

from homeassistant.components.switch import SwitchEntity

from .entity import BettaEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([BettaScheduleSwitch(entry.runtime_data)])


class BettaScheduleSwitch(BettaEntity, SwitchEntity):
    _attr_name = "Schedule enabled"

    def __init__(self, coordinator):
        super().__init__(coordinator, "schedule_enabled")

    @property
    def available(self):
        return super().available and self.coordinator.first_schedule is not None

    @property
    def is_on(self):
        s = self.coordinator.first_schedule
        return s.enabled if s is not None else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_update_schedule(enabled=True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.async_update_schedule(enabled=False)
