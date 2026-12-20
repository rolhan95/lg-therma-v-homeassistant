"""Base entity of the LG Therma V (Modbus) integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThermaVCoordinator


class ThermaVEntity(CoordinatorEntity[ThermaVCoordinator]):
    """Entity that shows one value of the coordinator."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ThermaVCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="LG",
            model=coordinator.profile.model,
        )


class ThermaVRegisterEntity(ThermaVEntity):
    """Entity whose value comes directly from one register."""

    @property
    def available(self) -> bool:
        """Return False if the register could not be read."""
        return super().available and self._key in self.coordinator.data.values
