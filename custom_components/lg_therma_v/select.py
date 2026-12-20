"""Selects: holding registers with a fixed set of values (operating mode).

Only created if write access and the experimental set points are allowed.
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ThermaVConfigEntry, ThermaVCoordinator
from .entity import ThermaVRegisterEntity, async_remove_entities
from .profiles import SelectDef

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermaVConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the selects if they are allowed."""
    coordinator = entry.runtime_data
    active = coordinator.select_keys
    async_remove_entities(
        hass,
        entry,
        "select",
        (d.key for d in coordinator.profile.selects if d.key not in active),
    )
    async_add_entities(
        ThermaVSelect(coordinator, definition)
        for definition in coordinator.profile.selects
        if definition.key in active
    )


class ThermaVSelect(ThermaVRegisterEntity, SelectEntity):
    """A register with a fixed set of values."""

    def __init__(self, coordinator: ThermaVCoordinator, definition: SelectDef) -> None:
        """Initialize the select."""
        super().__init__(coordinator, definition.key)
        self._definition = definition
        self._attr_options = list(definition.options)

    @property
    def current_option(self) -> str | None:
        """Return the option read from the heat pump.

        None if the heat pump reports a value that is not in the profile.
        """
        value = self.coordinator.data.values.get(self._key)
        return value if isinstance(value, str) else None

    async def async_select_option(self, option: str) -> None:
        """Write the option."""
        await self.coordinator.async_write_select(self._definition, option)
