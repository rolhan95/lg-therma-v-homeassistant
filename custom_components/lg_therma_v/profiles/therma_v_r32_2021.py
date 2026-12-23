"""Profile: LG Therma V R32 Monobloc (2021), Modbus RTU on the outdoor unit.

Developed for the HM121M U33 (12 kW). The base is the Modbus memory map LG
prints in the installation manual of the Therma V Monobloc 3 Series (coils
00001-00006, discrete 10001-10017, 30001-30013 and 40001-40010). That manual
does not name the HM121M U33. Everything beyond it (input 13 and 16-24) comes
from community sources: Home Assistant forum thread 496233, the TapHome
compatibility pages and the register list linked in evcc issue 19217.

Addressing: all addresses are 0-based protocol addresses. The LG manual
numbers registers 1-based with a leading type digit, so manual number 30013
is input register 12 and 40003 is holding register 2. Editions of the manual
disagree on the function codes of input and holding registers; measurements
are read as input registers and set points as holding registers, which works
on a real unit.

Units with the external PMBUSB00A module use a different register map and
need their own profile.

Notes on single addresses:

* discrete 0 is 1 if the flow rate is too LOW according to the LG manual. A
  real HM121M U33 reports 1 all the time while it heats without an error, so
  the entity shows the bare value (on/off) and makes no statement.
* discrete 6 is the disinfection of the hot water tank (LG manual), not its
  heater. The key "dhw_tank_heater" is kept so that existing entities stay.
  The heater of the tank is discrete 12.
* discrete 8 is the cooling status in the LG manual, but a real unit reported
  1 while it was heating. It has no entity; input 1 shows the state.
* the scale of input 13 (0.1 bar here, one source says 0.01 bar), input 24
  (revolutions per second here, the same number as Hz; one source converts to
  rpm) and the scale of input 22/23 are not
  confirmed
* input 16, 17, 20 and 21 are named differently by the sources. The names
  used here (refrigerant pipe, evaporator) fit the values of a real unit but
  are not confirmed, so the entities are disabled by default.

Some units answer input 8 (flow rate) and input 13 (water pressure) with 0
although water circulates. Such a 0 is shown as "unknown".

Writing: reading and writing of coils 0-2 is confirmed by all sources.
Writing of holding registers is not: some users report write errors for
holding 2. They are therefore only written if the user switches on the
experimental set points. Holding 9 (energy state) is written by evcc on newer
units; the heat pump only follows it if the energy state is set to "Modbus" on
its remote.

A real unit answered none of the input registers 25-62 and no holding
register 23-61, so it provides neither energy counters nor a pump capacity.

Deliberately not used: holding 1 is never written; coils 3-5 (start
disinfection, emergency stop, emergency operation) are neither read nor
written; input 36-45 (energy counters) and holding 23 (compressor modulation)
exist only on units built from 12/2023.
"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.number import NumberDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    EntityCategory,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfVolumeFlowRate,
)

from .model import (
    BinarySensorDef,
    ClimateDef,
    ConditionalLimits,
    NumberDef,
    Profile,
    RegisterBlock,
    RegisterRef,
    RegisterType,
    SelectDef,
    SensorDef,
    SwitchDef,
)

COIL = RegisterType.COIL
DISCRETE = RegisterType.DISCRETE
INPUT = RegisterType.INPUT
HOLDING = RegisterType.HOLDING

# A temperature at or below this value means "sensor not connected".
_SENSOR_FAULT_LIMIT = -64.9
# Room sensors that are not connected were also seen at about -57 °C.
_ROOM_SENSOR_FAULT_LIMIT = -40.0

# Energy states (LG manual, register 40010). 1 to 4 are the SG Ready states.
_ENERGY_STATES: dict[int, str] = {
    0: "not_used",
    1: "forced_off",
    2: "normal",
    3: "on_recommendation",
    4: "on_command",
    5: "on_command_step2",
    6: "on_recommendation_step1",
    7: "energy_saving",
    8: "super_energy_saving",
}


def _temperature(
    key: str,
    register_type: RegisterType,
    address: int,
    *,
    entity_category: EntityCategory | None = None,
    enabled_default: bool = True,
    min_valid: float = _SENSOR_FAULT_LIMIT,
) -> SensorDef:
    """Signed temperature with 0.1 °C resolution."""
    return SensorDef(
        key=key,
        register_type=register_type,
        address=address,
        scale=0.1,
        signed=True,
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        precision=1,
        min_valid=min_valid,
        entity_category=entity_category,
        enabled_default=enabled_default,
    )


BLOCKS: tuple[RegisterBlock, ...] = (
    RegisterBlock(COIL, 0, 3),
    RegisterBlock(DISCRETE, 0, 14),
    RegisterBlock(INPUT, 0, 14),
    RegisterBlock(INPUT, 16, 9),
    RegisterBlock(HOLDING, 0, 10),
)

BINARY_SENSORS: tuple[BinarySensorDef, ...] = (
    # Coils. With write access they are shown as switches (see SWITCHES).
    BinarySensorDef(key="heating_cooling_enabled", register_type=COIL, address=0),
    BinarySensorDef(key="dhw_enabled", register_type=COIL, address=1),
    BinarySensorDef(key="silent_mode", register_type=COIL, address=2),
    # Discrete inputs
    BinarySensorDef(
        key="water_flow_status",
        register_type=DISCRETE,
        address=0,
        # Meaning not confirmed (see the notes above): no device class, so
        # the entity shows on/off and never "problem".
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    BinarySensorDef(
        key="water_pump",
        register_type=DISCRETE,
        address=1,
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    BinarySensorDef(
        key="external_pump",
        register_type=DISCRETE,
        address=2,
        device_class=BinarySensorDeviceClass.RUNNING,
        enabled_default=False,
    ),
    BinarySensorDef(
        key="compressor",
        register_type=DISCRETE,
        address=3,
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    BinarySensorDef(key="defrost", register_type=DISCRETE, address=4),
    BinarySensorDef(
        key="dhw_heating",
        register_type=DISCRETE,
        address=5,
        device_class=BinarySensorDeviceClass.RUNNING,
        enabled_default=False,
    ),
    BinarySensorDef(
        key="dhw_tank_heater",
        register_type=DISCRETE,
        address=6,
        device_class=BinarySensorDeviceClass.RUNNING,
        enabled_default=False,
    ),
    BinarySensorDef(
        key="silent_mode_status",
        register_type=DISCRETE,
        address=7,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    BinarySensorDef(
        key="solar_pump",
        register_type=DISCRETE,
        address=9,
        device_class=BinarySensorDeviceClass.RUNNING,
        enabled_default=False,
    ),
    BinarySensorDef(
        key="backup_heater_step1",
        register_type=DISCRETE,
        address=10,
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    BinarySensorDef(
        key="backup_heater_step2",
        register_type=DISCRETE,
        address=11,
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    BinarySensorDef(
        key="dhw_booster_heater",
        register_type=DISCRETE,
        address=12,
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    BinarySensorDef(
        key="error",
        register_type=DISCRETE,
        address=13,
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

SENSORS: tuple[SensorDef, ...] = (
    # ---- Input registers (measurements) ----
    SensorDef(
        key="error_code",
        register_type=INPUT,
        address=0,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorDef(
        key="operation_state",
        register_type=INPUT,
        address=1,
        device_class=SensorDeviceClass.ENUM,
        options={0: "standby", 1: "cooling", 2: "heating"},
    ),
    _temperature("water_inlet_temperature", INPUT, 2),
    _temperature("water_outlet_temperature", INPUT, 3),
    _temperature("backup_heater_outlet_temperature", INPUT, 4, enabled_default=False),
    _temperature("dhw_tank_temperature", INPUT, 5),
    _temperature("solar_collector_temperature", INPUT, 6, enabled_default=False),
    _temperature("room_temperature", INPUT, 7, min_valid=_ROOM_SENSOR_FAULT_LIMIT),
    SensorDef(
        key="flow_rate",
        register_type=INPUT,
        address=8,
        scale=0.1,
        unit=UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        precision=1,
    ),
    _temperature("circuit2_flow_temperature", INPUT, 9, enabled_default=False),
    _temperature(
        "circuit2_room_temperature",
        INPUT,
        10,
        enabled_default=False,
        min_valid=_ROOM_SENSOR_FAULT_LIMIT,
    ),
    SensorDef(
        key="energy_state_input",
        register_type=INPUT,
        address=11,
        device_class=SensorDeviceClass.ENUM,
        options=_ENERGY_STATES,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    _temperature("outdoor_temperature", INPUT, 12),
    SensorDef(
        key="water_pressure",
        register_type=INPUT,
        address=13,
        scale=0.1,
        unit=UnitOfPressure.BAR,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        precision=1,
        # a filled system never has 0 bar: the unit does not provide the value
        min_valid=0.0,
    ),
    _temperature(
        "refrigerant_pipe_inlet_temperature",
        INPUT,
        16,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    _temperature(
        "refrigerant_pipe_outlet_temperature",
        INPUT,
        17,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    _temperature(
        "evaporator_inlet_temperature",
        INPUT,
        20,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    _temperature(
        "evaporator_outlet_temperature",
        INPUT,
        21,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    _temperature(
        "suction_temperature",
        INPUT,
        18,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    _temperature(
        "discharge_temperature",
        INPUT,
        19,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    SensorDef(
        key="refrigerant_high_pressure",
        register_type=INPUT,
        address=22,
        scale=0.01,
        unit=UnitOfPressure.BAR,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    SensorDef(
        key="refrigerant_low_pressure",
        register_type=INPUT,
        address=23,
        scale=0.01,
        unit=UnitOfPressure.BAR,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        enabled_default=False,
    ),
    SensorDef(
        key="compressor_frequency",
        register_type=INPUT,
        address=24,
        # revolutions per second; the same number as the frequency in Hz
        unit="rps",
        state_class=SensorStateClass.MEASUREMENT,
        precision=0,
    ),
    # ---- Holding registers (settings; see NUMBERS and SELECTS for writing) ----
    SensorDef(
        key="operation_mode",
        register_type=HOLDING,
        address=0,
        device_class=SensorDeviceClass.ENUM,
        options={0: "cool", 3: "auto", 4: "heat"},
    ),
    SensorDef(
        key="control_method",
        register_type=HOLDING,
        address=1,
        device_class=SensorDeviceClass.ENUM,
        options={0: "water_outlet", 1: "water_inlet", 2: "room_air"},
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    _temperature("target_temperature_circuit1", HOLDING, 2),
    SensorDef(
        key="auto_mode_offset_circuit1",
        register_type=HOLDING,
        address=4,
        signed=True,
        unit=UnitOfTemperature.KELVIN,
        precision=0,
    ),
    _temperature("target_temperature_circuit2", HOLDING, 5, enabled_default=False),
    SensorDef(
        key="auto_mode_offset_circuit2",
        register_type=HOLDING,
        address=7,
        signed=True,
        unit=UnitOfTemperature.KELVIN,
        precision=0,
        enabled_default=False,
    ),
    _temperature("dhw_target_temperature", HOLDING, 8),
    SensorDef(
        key="energy_state",
        register_type=HOLDING,
        address=9,
        device_class=SensorDeviceClass.ENUM,
        options=_ENERGY_STATES,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

# ---- Writable registers (only with write access) ----

# Coils 0-2: reading and writing is confirmed by all sources.
SWITCHES: tuple[SwitchDef, ...] = (
    SwitchDef(key="heating_cooling_enabled", address=0),
    SwitchDef(key="dhw_enabled", address=1),
    SwitchDef(key="silent_mode", address=2),
)

# Holding registers: writing is not confirmed for this model series ("some
# users get write errors"), so these need the extra option for set points.
# The limits are fixed and deliberately narrow.
NUMBERS: tuple[NumberDef, ...] = (
    NumberDef(
        key="target_temperature_circuit1",
        address=2,
        min_value=30,
        max_value=50,
        step=1,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        # With room air control the register holds the room set point.
        conditional_limits=(
            ConditionalLimits(
                key="control_method", value="room_air", min_value=16, max_value=30
            ),
        ),
    ),
    NumberDef(
        key="auto_mode_offset_circuit1",
        address=4,
        min_value=-5,
        max_value=5,
        step=1,
        unit=UnitOfTemperature.KELVIN,
    ),
    NumberDef(
        key="dhw_target_temperature",
        address=8,
        min_value=40,
        max_value=60,
        step=1,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
    ),
)

SELECTS: tuple[SelectDef, ...] = (
    SelectDef(
        key="operation_mode", address=0, options={"cool": 0, "auto": 3, "heat": 4}
    ),
    SelectDef(
        key="energy_state",
        address=9,
        options={option: raw for raw, option in _ENERGY_STATES.items()},
    ),
)

CLIMATES: tuple[ClimateDef, ...] = (
    ClimateDef(
        key="circuit1",
        power_switch_key="heating_cooling_enabled",
        mode_select_key="operation_mode",
        target_number_key="target_temperature_circuit1",
        hvac_modes={"heat": "heat", "cool": "cool", "auto": "auto"},
        control_method_key="control_method",
        current_temperature_keys={
            "water_outlet": "water_outlet_temperature",
            "water_inlet": "water_inlet_temperature",
            "room_air": "room_temperature",
        },
        default_current_temperature_key="water_outlet_temperature",
        operation_state_key="operation_state",
        heating_state="heating",
        cooling_state="cooling",
    ),
)

PROFILE = Profile(
    profile_id="therma_v_r32_2021",
    name="Therma V R32 Monobloc (2021)",
    model="Therma V R32 Monobloc",
    blocks=BLOCKS,
    sensors=SENSORS,
    binary_sensors=BINARY_SENSORS,
    connection_test=RegisterRef(INPUT, 3),
    inlet_temperature_key="water_inlet_temperature",
    outlet_temperature_key="water_outlet_temperature",
    flow_rate_key="flow_rate",
    defrost_key="defrost",
    water_pump_key="water_pump",
    switches=SWITCHES,
    numbers=NUMBERS,
    selects=SELECTS,
    climates=CLIMATES,
)
