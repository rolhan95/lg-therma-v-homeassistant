"""Climate entity for a heating circuit.

Optional: only created if write access, the experimental set points and the
climate entity are allowed. It writes through the same paths as the switch,
the select and the number, so limits, write lock and read-back check apply.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ThermaVConfigEntry, ThermaVCoordinator
from .entity import ThermaVEntity, async_remove_entities
from .profiles import ClimateDef

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermaVConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the climate entities if they are allowed."""
    coordinator = entry.runtime_data
    if not coordinator.write_settings.climate:
        async_remove_entities(
            hass, entry, "climate", (d.key for d in coordinator.profile.climates)
        )
        return
    async_add_entities(
        ThermaVClimate(coordinator, definition)
        for definition in coordinator.profile.climates
    )


class ThermaVClimate(ThermaVEntity, ClimateEntity):
    """A heating circuit: on/off, operating mode and target temperature."""

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: ThermaVCoordinator, definition: ClimateDef) -> None:
        """Initialize the climate entity."""
        super().__init__(coordinator, definition.key)
        profile = coordinator.profile
        self._definition = definition
        self._switch = next(
            d for d in profile.switches if d.key == definition.power_switch_key
        )
        self._select = next(
            d for d in profile.selects if d.key == definition.mode_select_key
        )
        self._number = next(
            d for d in profile.numbers if d.key == definition.target_number_key
        )
        self._option_to_mode = {
            option: HVACMode(mode) for option, mode in definition.hvac_modes.items()
        }
        self._mode_to_option = {
            mode: option for option, mode in self._option_to_mode.items()
        }
        self._attr_hvac_modes = [HVACMode.OFF, *self._mode_to_option]
        self._attr_target_temperature_step = self._number.step

    @property
    def _values(self) -> dict[str, Any]:
        return self.coordinator.data.values

    @property
    def available(self) -> bool:
        """Return False if one of the registers it is built from is missing."""
        return super().available and all(
            key in self._values
            for key in (self._switch.key, self._select.key, self._number.key)
        )

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return off, or the operating mode of the heat pump."""
        if self._values.get(self._switch.key) is not True:
            return HVACMode.OFF
        return self._option_to_mode.get(self._values.get(self._select.key))

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return what the heat pump is doing right now."""
        definition = self._definition
        if self._values.get(self._switch.key) is not True:
            return HVACAction.OFF
        if self.coordinator.data.defrosting:
            return HVACAction.DEFROSTING
        state = self._values.get(definition.operation_state_key)
        if state == definition.heating_state:
            return HVACAction.HEATING
        if state == definition.cooling_state:
            return HVACAction.COOLING
        return HVACAction.IDLE

    @property
    def current_temperature(self) -> float | None:
        """Return the temperature the heat pump controls to."""
        definition = self._definition
        key = definition.current_temperature_keys.get(
            str(self._values.get(definition.control_method_key)),
            definition.default_current_temperature_key,
        )
        value = self._values.get(key)
        return value if isinstance(value, (int, float)) else None

    @property
    def target_temperature(self) -> float | None:
        """Return the set point read from the heat pump."""
        value = self._values.get(self._number.key)
        return value if isinstance(value, (int, float)) else None

    @property
    def min_temp(self) -> float:
        """Return the lowest set point that may be written right now."""
        return self.coordinator.number_limits(self._number)[0]

    @property
    def max_temp(self) -> float:
        """Return the highest set point that may be written right now."""
        return self.coordinator.number_limits(self._number)[1]

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Switch the circuit off, or select the mode and switch it on."""
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
            return
        option = self._mode_to_option[hvac_mode]
        if self._values.get(self._select.key) != option:
            await self.coordinator.async_write_select(self._select, option)
        await self.async_turn_on()

    async def async_turn_on(self) -> None:
        """Switch heating/cooling on with the mode the heat pump has."""
        if self._values.get(self._switch.key) is not True:
            await self.coordinator.async_write_switch(self._switch, True)

    async def async_turn_off(self) -> None:
        """Switch heating/cooling off."""
        if self._values.get(self._switch.key) is not False:
            await self.coordinator.async_write_switch(self._switch, False)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Write the set point, after the mode if one was given."""
        if (hvac_mode := kwargs.get(ATTR_HVAC_MODE)) is not None:
            await self.async_set_hvac_mode(hvac_mode)
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is not None:
            await self.coordinator.async_write_number(self._number, temperature)
