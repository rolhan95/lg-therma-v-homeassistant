"""Sensors: register values and calculated values of the heat pump."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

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
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData, RestoreEntity
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import PowerConverter

from .const import (
    CONF_POWER_SENSOR,
    COP_WINDOW_SLOT_SECONDS,
    COP_WINDOW_SLOTS,
    KEY_COP,
    KEY_COP_24H,
    KEY_EXTRACTED_ENERGY,
    KEY_THERMAL_ENERGY,
    KEY_THERMAL_POWER,
    MIN_ENERGY_FOR_COP_24H,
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
        entities.append(Cop24hSensor(coordinator, power_sensor))
    else:
        # The power sensor was removed from the options: remove the COP entities.
        async_remove_entities(hass, entry, "sensor", [KEY_COP, KEY_COP_24H])
    async_add_entities(entities)


def electrical_power_w(hass: HomeAssistant, entity_id: str) -> float | None:
    """Return the state of an external power sensor in W, None if unknown."""
    state = hass.states.get(entity_id)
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

    @property
    def native_value(self) -> float | None:
        """Return thermal power divided by electrical power."""
        data = self.coordinator.data
        if data.defrosting or data.thermal_power is None or data.thermal_power <= 0:
            return None
        electrical = electrical_power_w(self.hass, self._power_entity_id)
        if electrical is None or electrical < MIN_POWER_FOR_COP:
            return None
        return round(data.thermal_power * 1000 / electrical, 2)


@dataclass
class CopWindowData(ExtraStoredData):
    """Energy per time slot of the COP window, kept across restarts."""

    # slot number -> (net heat in kWh, electrical energy in kWh)
    slots: dict[int, tuple[float, float]]

    def as_dict(self) -> dict[str, Any]:
        """Return the slots in a form that can be stored as JSON."""
        return {
            "slots": [
                [slot, round(heat, 5), round(electrical, 5)]
                for slot, (heat, electrical) in sorted(self.slots.items())
            ]
        }

    @classmethod
    def from_dict(cls, restored: dict[str, Any]) -> Self | None:
        """Read stored slots; None if the data cannot be used."""
        try:
            return cls(
                {
                    int(slot): (float(heat), float(electrical))
                    for slot, heat, electrical in restored["slots"]
                }
            )
        except KeyError, TypeError, ValueError:
            return None


class Cop24hSensor(ThermaVEntity, RestoreEntity, SensorEntity):
    """Coefficient of performance over the last 24 hours.

    Net heat (heat delivered minus heat taken out of the water while
    defrosting) divided by the electrical energy, both added up over a
    sliding window. The electrical energy is the power of the external sensor
    integrated over the poll cycles, so standby consumption counts as well.
    An interval only counts if both sides are known: without a value of the
    power sensor, or without data from the heat pump, neither heat nor
    electricity is added. The window survives restarts.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _unrecorded_attributes = frozenset(
        {"thermal_energy", "electrical_energy", "hours_covered"}
    )

    def __init__(self, coordinator: ThermaVCoordinator, power_entity_id: str) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, KEY_COP_24H)
        self._power_entity_id = power_entity_id
        self._slots: dict[int, list[float]] = {}
        self._last_time: datetime | None = None
        self._last_power: float | None = None
        self._last_net = 0.0

    @staticmethod
    def _slot(moment: datetime) -> int:
        return int(moment.timestamp()) // COP_WINDOW_SLOT_SECONDS

    def _net_heat(self) -> float:
        data = self.coordinator.data
        return data.heat_energy - data.extracted_energy

    def _prune(self, now: datetime) -> None:
        """Drop the slots that are older than the window."""
        first = self._slot(now) - COP_WINDOW_SLOTS + 1
        for slot in [slot for slot in self._slots if slot < first]:
            del self._slots[slot]

    async def async_added_to_hass(self) -> None:
        """Restore the window from before the restart."""
        await super().async_added_to_hass()
        extra = await self.async_get_last_extra_data()
        if extra is not None and (restored := CopWindowData.from_dict(extra.as_dict())):
            self._slots = {slot: list(pair) for slot, pair in restored.slots.items()}
        now = dt_util.utcnow()
        self._prune(now)
        # Counting starts now: energy from before this moment is not added.
        self._last_time = now
        self._last_power = electrical_power_w(self.hass, self._power_entity_id)
        self._last_net = self._net_heat()

    @property
    def extra_restore_state_data(self) -> CopWindowData:
        """Return the window so that it is stored with the state."""
        return CopWindowData(
            {slot: (pair[0], pair[1]) for slot, pair in self._slots.items()}
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Add the energy of the last cycle before the state is written."""
        self._count()
        super()._handle_coordinator_update()

    def _count(self) -> None:
        if not self.coordinator.last_update_success:
            # No data from the heat pump: the interval is judged by its
            # length once data comes back.
            return
        now = dt_util.utcnow()
        net = self._net_heat()
        power = electrical_power_w(self.hass, self._power_entity_id)
        if (
            power is not None
            and self._last_power is not None
            and self._last_time is not None
        ):
            seconds = (now - self._last_time).total_seconds()
            if 0 < seconds <= self.coordinator.max_gap:
                mean_power = max(0.0, (self._last_power + power) / 2)
                pair = self._slots.setdefault(self._slot(now), [0.0, 0.0])
                pair[0] += net - self._last_net
                pair[1] += mean_power * seconds / 3_600_000
        self._last_time = now
        self._last_power = power
        self._last_net = net
        self._prune(now)

    def _window(self) -> tuple[float, float]:
        """Return net heat and electrical energy of the window in kWh."""
        first = self._slot(dt_util.utcnow()) - COP_WINDOW_SLOTS + 1
        pairs = [pair for slot, pair in self._slots.items() if slot >= first]
        return sum(pair[0] for pair in pairs), sum(pair[1] for pair in pairs)

    @property
    def native_value(self) -> float | None:
        """Return net heat divided by electrical energy of the window."""
        heat, electrical = self._window()
        if electrical < MIN_ENERGY_FOR_COP_24H or heat <= 0:
            return None
        return round(heat / electrical, 2)

    @property
    def extra_state_attributes(self) -> dict[str, float]:
        """Return the energy the value is calculated from."""
        heat, electrical = self._window()
        return {
            "thermal_energy": round(heat, 3),
            "electrical_energy": round(electrical, 3),
            "hours_covered": round(
                len(self._slots) * COP_WINDOW_SLOT_SECONDS / 3600, 1
            ),
        }
