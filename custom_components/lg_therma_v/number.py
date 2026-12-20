"""Numbers: set points in holding registers.

Only created if write access and the experimental set points are allowed.
"""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ThermaVConfigEntry, ThermaVCoordinator
from .entity import ThermaVRegisterEntity, async_remove_entities
from .profiles import NumberDef

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermaVConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the set points if they are allowed."""
    coordinator = entry.runtime_data
    active = coordinator.number_keys
    async_remove_entities(
        hass,
        entry,
        "number",
        (d.key for d in coordinator.profile.numbers if d.key not in active),
    )
    async_add_entities(
        ThermaVNumber(coordinator, definition)
        for definition in coordinator.profile.numbers
        if definition.key in active
    )


class ThermaVNumber(ThermaVRegisterEntity, NumberEntity):
    """A set point with fixed limits.

    A value is entered in a box, not with a slider, so that no intermediate
    values are sent while dragging.
    """

    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: ThermaVCoordinator, definition: NumberDef) -> None:
        """Initialize the number."""
        super().__init__(coordinator, definition.key)
        self._definition = definition
        self._attr_device_class = definition.device_class
        self._attr_native_unit_of_measurement = definition.unit
        self._attr_native_step = definition.step

    @property
    def native_min_value(self) -> float:
        """Return the lowest value that may be written right now."""
        return self.coordinator.number_limits(self._definition)[0]

    @property
    def native_max_value(self) -> float:
        """Return the highest value that may be written right now."""
        return self.coordinator.number_limits(self._definition)[1]

    @property
    def native_value(self) -> float | None:
        """Return the set point read from the heat pump."""
        value = self.coordinator.data.values.get(self._key)
        return value if isinstance(value, (int, float)) else None

    async def async_set_native_value(self, value: float) -> None:
        """Write the set point."""
        await self.coordinator.async_write_number(self._definition, value)
