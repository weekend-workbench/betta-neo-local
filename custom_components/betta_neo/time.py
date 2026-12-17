"""The first existing device schedule's start/end, in the device's local clock."""

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.exceptions import HomeAssistantError

from .entity import BettaEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        BettaScheduleTime(entry.runtime_data, field) for field in ("start", "end")
    )


class BettaScheduleTime(BettaEntity, TimeEntity):
    def __init__(self, coordinator, field):
        super().__init__(coordinator, f"schedule_{field}")
        self.field = field
        self._attr_name = f"Schedule {field}"

    @property
    def available(self):
        return super().available and self.coordinator.first_schedule is not None

    @property
    def native_value(self):
        if (s := self.coordinator.first_schedule) is None:
            return None
        minute = getattr(s, self.field)
        return time(minute // 60, minute % 60)

    async def async_set_value(self, value):
        if value.second or value.microsecond:
            raise HomeAssistantError("The device schedule supports whole minutes")
        await self.coordinator.async_update_schedule(
            **{self.field: value.hour * 60 + value.minute}
        )
