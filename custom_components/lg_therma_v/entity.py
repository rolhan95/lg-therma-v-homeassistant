"""Base entity of the LG Therma V (Modbus) integration."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ThermaVConfigEntry, ThermaVCoordinator


@callback
def async_remove_entities(
    hass: HomeAssistant, entry: ThermaVConfigEntry, platform: str, keys: Iterable[str]
) -> None:
    """Remove entities of one platform that are no longer provided.

    A value is shown by exactly one entity: with write access a coil is a
    switch instead of a binary sensor and a set point is a number instead of
    a sensor. When the options change, the entity of the other kind goes away.
    """
    registry = er.async_get(hass)
    for key in keys:
        if entity_id := registry.async_get_entity_id(
            platform, DOMAIN, f"{entry.entry_id}_{key}"
        ):
            registry.async_remove(entity_id)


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
