"""Data model of a device profile."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.number import NumberDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory


class RegisterType(StrEnum):
    """The four Modbus data tables."""

    COIL = "coil"  # function code 01
    DISCRETE = "discrete"  # function code 02
    HOLDING = "holding"  # function code 03
    INPUT = "input"  # function code 04


@dataclass(frozen=True, slots=True)
class RegisterRef:
    """One address in one of the Modbus tables (0-based protocol address)."""

    register_type: RegisterType
    address: int


@dataclass(frozen=True, slots=True)
class RegisterBlock:
    """Contiguous addresses that are read with a single request."""

    register_type: RegisterType
    start: int
    count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SensorDef:
    """A numeric or enum value read from an input or holding register.

    ``key`` is the unique id suffix and the translation key of the entity.
    """

    key: str
    register_type: RegisterType
    address: int
    # raw value * scale = value in ``unit``
    scale: float = 1.0
    # interpret the 16 bit raw value as two's complement
    signed: bool = False
    unit: str | None = None
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    precision: int | None = None
    # raw value -> option key (state translation); makes the sensor an enum
    options: dict[int, str] | None = None
    # scaled values at or below this limit mean "sensor not connected"
    min_valid: float | None = None
    entity_category: EntityCategory | None = None
    enabled_default: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class BinarySensorDef:
    """An on/off value read from a coil or a discrete input."""

    key: str
    register_type: RegisterType
    address: int
    device_class: BinarySensorDeviceClass | None = None
    entity_category: EntityCategory | None = None
    enabled_default: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchDef:
    """A coil that can be switched.

    ``key`` must be the key of the binary sensor that reads the same coil.
    With write access the switch replaces that binary sensor.
    """

    key: str
    address: int
    entity_category: EntityCategory | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ConditionalLimits:
    """Other limits of a set point while another value has a certain state."""

    key: str
    value: str
    min_value: float
    max_value: float


@dataclass(frozen=True, slots=True, kw_only=True)
class NumberDef:
    """A set point in a holding register that can be written.

    ``key`` must be the key of the sensor that reads the same register; the
    scale and the sign are taken from that sensor. With write access for set
    points the number replaces that sensor. The limits are fixed: values
    outside of them are never sent to the heat pump.
    """

    key: str
    address: int
    min_value: float
    max_value: float
    step: float
    unit: str | None = None
    device_class: NumberDeviceClass | None = None
    conditional_limits: tuple[ConditionalLimits, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SelectDef:
    """A holding register with a fixed set of values that can be written.

    ``key`` must be the key of the enum sensor that reads the same register.
    """

    key: str
    address: int
    # option key -> raw value that is written
    options: dict[str, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class ClimateDef:
    """A heating circuit shown as a climate entity.

    It is built from other definitions of the profile: the switch that turns
    heating/cooling on, the select with the operating mode and the number
    with the target temperature.
    """

    key: str
    power_switch_key: str
    mode_select_key: str
    target_number_key: str
    # select option -> HVAC mode ("heat", "cool", "auto")
    hvac_modes: dict[str, str]
    # sensor with the control method and, per state, the current temperature
    control_method_key: str
    current_temperature_keys: dict[str, str]
    default_current_temperature_key: str
    # enum sensor with the operating state and its states
    operation_state_key: str
    heating_state: str
    cooling_state: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Profile:
    """Register map of one model series."""

    profile_id: str
    name: str
    model: str
    blocks: tuple[RegisterBlock, ...]
    sensors: tuple[SensorDef, ...]
    binary_sensors: tuple[BinarySensorDef, ...]
    # register that is read to test the connection in the config flow
    connection_test: RegisterRef
    # keys of the values used for the calculated sensors
    inlet_temperature_key: str
    outlet_temperature_key: str
    flow_rate_key: str  # value in l/min
    defrost_key: str
    # binary sensor of the water pump: a flow rate of 0 while it runs is not
    # a measurement but a value the heat pump does not provide
    water_pump_key: str
    # writable registers; only used if write access is allowed
    switches: tuple[SwitchDef, ...] = ()
    numbers: tuple[NumberDef, ...] = ()
    selects: tuple[SelectDef, ...] = ()
    climates: tuple[ClimateDef, ...] = ()
    notes: tuple[str, ...] = field(default=())
