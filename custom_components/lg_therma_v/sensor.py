"""Sensors: register values and calculated values of the heat pump."""

from __future__ import annotations

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util.unit_conversion import PowerConverter

from .const import (
    CONF_POWER_SENSOR,
    KEY_COP,
    KEY_EXTRACTED_ENERGY,
    KEY_THERMAL_ENERGY,
    KEY_THERMAL_POWER,
    MIN_POWER_FOR_COP,
)
from .coordinator import ThermaVConfigEntry, ThermaVCoordinator
from .entity import ThermaVEntity, ThermaVRegisterEntity, async_remove_entities
from .profiles import SensorDef

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ThermaVConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors of the profile and the calculated sensors."""
    coordinator = entry.runtime_data
    # Set points and the operating mode that can be written are shown as
    # number and select entities instead.
    replaced = coordinator.number_keys | coordinator.select_keys
    async_remove_entities(hass, entry, "sensor", replaced)
    entities: list[SensorEntity] = [
        ThermaVSensor(coordinator, definition)
        for definition in coordinator.profile.sensors
        if definition.key not in replaced
    ]
    entities.append(ThermalPowerSensor(coordinator))
    entities.append(EnergySensor(coordinator, KEY_THERMAL_ENERGY))
    entities.append(EnergySensor(coordinator, KEY_EXTRACTED_ENERGY))
    if power_sensor := entry.options.get(CONF_POWER_SENSOR):
        entities.append(CopSensor(coordinator, power_sensor))
    else:
        # The power sensor was removed from the options: remove the COP entity.
        async_remove_entities(hass, entry, "sensor", [KEY_COP])
    async_add_entities(entities)


class ThermaVSensor(ThermaVRegisterEntity, SensorEntity):
    """Value read from an input or holding register."""

    def __init__(self, coordinator: ThermaVCoordinator, definition: SensorDef) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, definition.key)
        self._attr_device_class = definition.device_class
        self._attr_state_class = definition.state_class
        self._attr_native_unit_of_measurement = definition.unit
        self._attr_suggested_display_precision = definition.precision
        self._attr_entity_category = definition.entity_category
        self._attr_entity_registry_enabled_default = definition.enabled_default
        if definition.options is not None:
            self._attr_options = list(definition.options.values())

    @property
    def native_value(self) -> StateType:
        """Return the decoded register value."""
        return self.coordinator.data.values.get(self._key)


class ThermalPowerSensor(ThermaVEntity, SensorEntity):
    """Thermal power calculated from flow rate and temperature difference.

    While the heat pump defrosts the value is unknown, so defrost phases do
    not distort the live value and its statistics.
    """

    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: ThermaVCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, KEY_THERMAL_POWER)

    @property
    def native_value(self) -> float | None:
        """Return the thermal power in kW."""
        data = self.coordinator.data
        if data.defrosting or data.thermal_power is None:
            return None
        return round(data.thermal_power, 3)


class EnergySensor(ThermaVEntity, RestoreSensor):
    """Energy counter that survives restarts.

    ``thermal_energy`` counts the heat delivered to the water,
    ``extracted_energy`` the heat taken out of the water (defrost, cooling).
    The coordinator integrates the power; this entity adds the value that was
    stored before the last restart.
    """

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: ThermaVCoordinator, key: str) -> None:
        """Initialize the counter."""
        super().__init__(coordinator, key)
        self._offset = 0.0

    def _session_energy(self) -> float:
        data = self.coordinator.data
        if self._key == KEY_THERMAL_ENERGY:
            return data.heat_energy
        return data.extracted_energy

    async def async_added_to_hass(self) -> None:
        """Restore the counter value from before the restart."""
        await super().async_added_to_hass()
        last = await self.async_get_last_sensor_data()
        if last is not None and isinstance(last.native_value, (int, float)):
            self._offset = float(last.native_value) - self._session_energy()

    @property
    def native_value(self) -> float | None:
        """Return the counter value in kWh.

        Unknown as long as nothing was ever counted and there is no thermal
        power: 0 kWh would look like a measurement. A counter that has a value
        keeps it.
        """
        value = round(self._offset + self._session_energy(), 4)
        if value == 0 and self.coordinator.data.thermal_power is None:
            return None
        return value


class CopSensor(ThermaVEntity, SensorEntity):
    """Coefficient of performance from an external electrical power sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: ThermaVCoordinator, power_entity_id: str) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, KEY_COP)
        self._power_entity_id = power_entity_id

    def _electrical_power_w(self) -> float | None:
        state = self.hass.states.get(self._power_entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if unit and unit != UnitOfPower.WATT:
            if unit not in PowerConverter.VALID_UNITS:
                return None
            value = PowerConverter.convert(value, unit, UnitOfPower.WATT)
        return value

    @property
    def native_value(self) -> float | None:
        """Return thermal power divided by electrical power."""
        data = self.coordinator.data
        if data.defrosting or data.thermal_power is None or data.thermal_power <= 0:
            return None
        electrical = self._electrical_power_w()
        if electrical is None or electrical < MIN_POWER_FOR_COP:
            return None
        return round(data.thermal_power * 1000 / electrical, 2)
