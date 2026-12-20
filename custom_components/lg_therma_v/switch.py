"""Switches: coils of the heat pump. Only created with write access."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ThermaVConfigEntry, ThermaVCoordinator
from .entity import ThermaVRegisterEntity, async_remove_entities
from .profiles import SwitchDef

# Writes are serialized by the client; one write at a time per platform.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermaVConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the switches if write access is allowed."""
    coordinator = entry.runtime_data
    active = coordinator.switch_keys
    async_remove_entities(
        hass,
        entry,
        "switch",
        (d.key for d in coordinator.profile.switches if d.key not in active),
    )
    async_add_entities(
        ThermaVSwitch(coordinator, definition)
        for definition in coordinator.profile.switches
        if definition.key in active
    )


class ThermaVSwitch(ThermaVRegisterEntity, SwitchEntity):
    """A coil that is switched and read back."""

    def __init__(self, coordinator: ThermaVCoordinator, definition: SwitchDef) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, definition.key)
        self._definition = definition
        self._attr_entity_category = definition.entity_category

    @property
    def is_on(self) -> bool | None:
        """Return the state of the coil."""
        value = self.coordinator.data.values.get(self._key)
        return value if isinstance(value, bool) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the coil on."""
        await self.coordinator.async_write_switch(self._definition, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the coil off."""
        await self.coordinator.async_write_switch(self._definition, False)
