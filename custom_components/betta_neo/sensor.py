"""Sensors backed by declared schema metadata and authenticated LAN reads."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)

from .entity import BettaEntity

# key, name, unit, device class, state class, scale, skimmer, category, enum options
SENSORS = (
    (
        "111",
        "Battery remaining runtime",
        UnitOfTime.HOURS,
        SensorDeviceClass.DURATION,
        SensorStateClass.MEASUREMENT,
        0,
        True,
        None,
        None,
    ),
    (
        "112",
        "Pool temperature",
        UnitOfTemperature.CELSIUS,
        SensorDeviceClass.TEMPERATURE,
        SensorStateClass.MEASUREMENT,
        1,
        True,
        None,
        None,
    ),
    (
        "116",
        "Solar efficiency",
        PERCENTAGE,
        None,
        SensorStateClass.MEASUREMENT,
        0,
        True,
        None,
        None,
    ),
    (
        "123",
        "Operating state",
        None,
        SensorDeviceClass.ENUM,
        None,
        0,
        True,
        None,
        ["running", "paused", "stop"],
    ),
    ("115", "Fault bitmap", None, None, None, 0, True, EntityCategory.DIAGNOSTIC, None),
    (
        "132",
        "Maximum battery runtime",
        UnitOfTime.HOURS,
        SensorDeviceClass.DURATION,
        None,
        0,
        True,
        EntityCategory.DIAGNOSTIC,
        None,
    ),
    (
        "102",
        "Skimmer firmware",
        None,
        None,
        None,
        0,
        True,
        EntityCategory.DIAGNOSTIC,
        None,
    ),
    (
        "108",
        "Gateway firmware",
        None,
        None,
        None,
        0,
        False,
        EntityCategory.DIAGNOSTIC,
        None,
    ),
)


async def async_setup_entry(hass, entry, async_add_entities):
    c = entry.runtime_data
    async_add_entities(BettaSensor(c, item) for item in SENSORS if item[0] in c.data)


class BettaSensor(BettaEntity, SensorEntity):
    def __init__(self, coordinator, item):
        (
            key,
            name,
            unit,
            device_class,
            state_class,
            scale,
            skimmer,
            category,
            options,
        ) = item
        super().__init__(coordinator, key, skimmer=skimmer)
        self.dp = key
        self.scale = scale
        self._attr_name = name
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_state_class = state_class
        self._attr_entity_category = category
        self._attr_options = options

    @property
    def available(self):
        return super().available and self.dp in self.coordinator.data

    @property
    def native_value(self):
        value = self.coordinator.data.get(self.dp)
        if type(value) in (int, float) and self.scale:
            return value / (10**self.scale)
        return value
