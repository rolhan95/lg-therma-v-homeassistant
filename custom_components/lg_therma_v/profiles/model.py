"""Data model of a device profile."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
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
    # scaled values below this limit mean "sensor not connected"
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
    notes: tuple[str, ...] = field(default=())
