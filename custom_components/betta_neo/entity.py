"""Shared identity and skimmer/gateway availability."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_DEVICE_ID, DOMAIN
from .coordinator import BettaCoordinator


class BettaEntity(CoordinatorEntity[BettaCoordinator]):
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: BettaCoordinator, key: str, *, skimmer: bool = True
    ):
        super().__init__(coordinator)
        entry = coordinator.config_entry
        device_id = entry.data[CONF_DEVICE_ID]
        self._attr_unique_id = f"{device_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name="Betta skimmer",
            manufacturer="Betta",
            model="Neo via gateway",
        )
        self._skimmer = skimmer

    @property
    def available(self) -> bool:
        return super().available and (
            not self._skimmer or self.coordinator.data.get("106") is False
        )
