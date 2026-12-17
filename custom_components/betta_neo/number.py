"""How long a remote forward/backward drive may run before HA sends Stop."""

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import EntityCategory, UnitOfTime

from .entity import BettaEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([BettaDriveLimit(entry.runtime_data)])


class BettaDriveLimit(BettaEntity, RestoreNumber):
    _attr_name = "Drive time limit"
    _attr_icon = "mdi:timer-stop-outline"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = 600
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    def __init__(self, coordinator):
        super().__init__(coordinator, "drive_time_limit", skimmer=False)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.coordinator.drive_limit = float(last.native_value)

    @property
    def native_value(self):
        return self.coordinator.drive_limit

    async def async_set_native_value(self, value):
        self.coordinator.drive_limit = float(value)
        self.coordinator.async_update_listeners()
