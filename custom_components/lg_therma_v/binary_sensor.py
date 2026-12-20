"""Binary sensors: coils and discrete inputs of the heat pump."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ThermaVConfigEntry, ThermaVCoordinator
from .entity import ThermaVRegisterEntity, async_remove_entities
from .profiles import BinarySensorDef

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermaVConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the binary sensors of the profile.

    Coils that are shown as switches (write access) get no binary sensor.
    """
    coordinator = entry.runtime_data
    switch_keys = coordinator.switch_keys
    async_remove_entities(hass, entry, "binary_sensor", switch_keys)
    async_add_entities(
        ThermaVBinarySensor(coordinator, definition)
        for definition in coordinator.profile.binary_sensors
        if definition.key not in switch_keys
    )


class ThermaVBinarySensor(ThermaVRegisterEntity, BinarySensorEntity):
    """On/off value read from a coil or a discrete input."""

    def __init__(
        self, coordinator: ThermaVCoordinator, definition: BinarySensorDef
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, definition.key)
        self._attr_device_class = definition.device_class
        self._attr_entity_category = definition.entity_category
        self._attr_entity_registry_enabled_default = definition.enabled_default

    @property
    def is_on(self) -> bool | None:
        """Return the state of the register."""
        value = self.coordinator.data.values.get(self._key)
        return value if isinstance(value, bool) else None
