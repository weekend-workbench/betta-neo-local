"""Skimmer link and charging state; gateway reachability is separate."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory

from .entity import BettaEntity


async def async_setup_entry(hass, entry, async_add_entities):
    c = entry.runtime_data
    async_add_entities([BettaLinkSensor(c), BettaChargingSensor(c)])


class BettaLinkSensor(BettaEntity, BinarySensorEntity):
    _attr_name = "Skimmer connection"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "skimmer_connection", skimmer=False)

    @property
    def is_on(self):
        flag = self.coordinator.data.get("106")
        return None if not isinstance(flag, bool) else not flag


class BettaChargingSensor(BettaEntity, BinarySensorEntity):
    _attr_name = "Charging"
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator):
        super().__init__(coordinator, "131")

    @property
    def is_on(self):
        value = self.coordinator.data.get("131")
        return value if isinstance(value, bool) else None
