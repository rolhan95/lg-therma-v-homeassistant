"""Tests for the calculated sensors: thermal power, energy counters and COP."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_component import DATA_INSTANCES
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from custom_components.lg_therma_v.const import (
    CONF_FIXED_FLOW_RATE,
    CONF_FLOW_SENSOR,
    CONF_POWER_SENSOR,
    CONF_SCAN_INTERVAL,
)
from custom_components.lg_therma_v.coordinator import thermal_power_kw
from custom_components.lg_therma_v.sensor import CopWindowData

from .common import advance, entity_id, state_of
from .conftest import FakeHeatPump

# 20.0 l/min * (35.2 - 30.1) K * 4.186 / 60
POWER = 20.0 * 5.1 * 4.186 / 60


def test_thermal_power_formula() -> None:
    """flow [l/min] * delta T [K] * 4.186 / 60 = kW."""
    assert thermal_power_kw(20.0, 35.2, 30.1) == pytest.approx(7.1162, abs=1e-4)
    assert thermal_power_kw(20.0, 25.0, 30.1) == pytest.approx(-7.1162, abs=1e-4)
    assert thermal_power_kw(0.0, 35.2, 30.1) == 0
    assert thermal_power_kw(None, 35.2, 30.1) is None
    assert thermal_power_kw(20.0, None, 30.1) is None


async def test_thermal_power_sensor(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The live value is calculated from flow rate and temperature difference."""
    state = hass.states.get(entity_id(hass, loaded_entry, "sensor", "thermal_power"))
    assert float(state.state) == pytest.approx(POWER, abs=1e-3)
    assert state.attributes["unit_of_measurement"] == "kW"
    assert state.attributes["device_class"] == "power"
    assert state.attributes["state_class"] == "measurement"


async def test_defrost_is_excluded_from_live_value_but_counted(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """During defrost the live value is unknown; the energy has its own counter."""
    entry = loaded_entry

    # 30 s of heating
    await advance(hass, freezer, 30)
    heating_energy = POWER * 30 / 3600
    assert float(state_of(hass, entry, "sensor", "thermal_energy")) == pytest.approx(
        heating_energy, abs=1e-4
    )
    assert float(state_of(hass, entry, "sensor", "extracted_energy")) == 0

    # defrost starts: the outlet is colder than the inlet
    heat_pump.registers["discrete"][4] = 1
    heat_pump.registers["input"][3] = 250
    await advance(hass, freezer, 30)
    assert state_of(hass, entry, "sensor", "thermal_power") == STATE_UNKNOWN
    # +7.1 kW -> -7.1 kW: the mean of this interval is zero
    assert float(state_of(hass, entry, "sensor", "thermal_energy")) == pytest.approx(
        heating_energy, abs=1e-4
    )

    # 30 s of defrost
    await advance(hass, freezer, 30)
    assert state_of(hass, entry, "sensor", "thermal_power") == STATE_UNKNOWN
    assert float(state_of(hass, entry, "sensor", "extracted_energy")) == pytest.approx(
        POWER * 30 / 3600, abs=1e-4
    )
    # the main counter never goes down
    assert float(state_of(hass, entry, "sensor", "thermal_energy")) == pytest.approx(
        heating_energy, abs=1e-4
    )

    # defrost ends
    heat_pump.registers["discrete"][4] = 0
    heat_pump.registers["input"][3] = 352
    await advance(hass, freezer, 30)
    assert float(state_of(hass, entry, "sensor", "thermal_power")) == pytest.approx(
        POWER, abs=1e-3
    )


async def test_energy_sensor_attributes(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Both counters can be used in the energy dashboard."""
    for key in ("thermal_energy", "extracted_energy"):
        state = hass.states.get(entity_id(hass, loaded_entry, "sensor", key))
        assert state.attributes["unit_of_measurement"] == "kWh"
        assert state.attributes["device_class"] == "energy"
        assert state.attributes["state_class"] == "total_increasing"


async def test_no_energy_is_counted_for_gaps(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Time without data (connection lost) adds no energy."""
    entry = loaded_entry
    heat_pump.respond = False
    await advance(hass, freezer, 30)
    await advance(hass, freezer, 60)
    heat_pump.respond = True
    await advance(hass, freezer, 120)
    assert float(state_of(hass, entry, "sensor", "thermal_energy")) == 0

    # counting continues with the next complete interval
    await advance(hass, freezer, 30)
    assert float(state_of(hass, entry, "sensor", "thermal_energy")) == pytest.approx(
        POWER * 30 / 3600, abs=1e-4
    )


async def test_energy_counter_is_restored(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """After a restart the counter continues from the stored value."""
    registry = er.async_get(hass)
    energy = registry.async_get_or_create(
        "sensor",
        "lg_therma_v",
        f"{config_entry.entry_id}_thermal_energy",
        config_entry=config_entry,
    )
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(energy.entity_id, "123.4567"),
                {"native_value": 123.4567, "native_unit_of_measurement": "kWh"},
            )
        ],
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert float(state_of(hass, config_entry, "sensor", "thermal_energy")) == 123.4567
    assert float(state_of(hass, config_entry, "sensor", "extracted_energy")) == 0

    await advance(hass, freezer, 30)
    assert float(
        state_of(hass, config_entry, "sensor", "thermal_energy")
    ) == pytest.approx(123.4567 + POWER * 30 / 3600, abs=1e-4)


@pytest.mark.parametrize(
    ("power_state", "unit", "expected"),
    [
        ("2000", "W", pytest.approx(POWER * 1000 / 2000, abs=0.01)),
        ("2.0", "kW", pytest.approx(POWER * 1000 / 2000, abs=0.01)),
        ("20", "W", None),  # standby consumption: no COP
        ("unavailable", "W", None),
        ("abc", "W", None),
    ],
)
async def test_cop_sensor(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    power_state: str,
    unit: str,
    expected,
) -> None:
    """The COP is thermal power divided by the external electrical power."""
    hass.config_entries.async_update_entry(
        config_entry,
        options={CONF_SCAN_INTERVAL: 30, CONF_POWER_SENSOR: "sensor.hp_power"},
    )
    hass.states.async_set("sensor.hp_power", power_state, {"unit_of_measurement": unit})
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = state_of(hass, config_entry, "sensor", "cop")
    if expected is None:
        assert state == STATE_UNKNOWN
    else:
        assert float(state) == expected


async def test_cop_is_unknown_during_defrost(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """Defrost phases do not produce a COP."""
    hass.config_entries.async_update_entry(
        config_entry,
        options={CONF_SCAN_INTERVAL: 30, CONF_POWER_SENSOR: "sensor.hp_power"},
    )
    hass.states.async_set("sensor.hp_power", "2000", {"unit_of_measurement": "W"})
    heat_pump.registers["discrete"][4] = 1
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert state_of(hass, config_entry, "sensor", "cop") == STATE_UNKNOWN


COP_OPTIONS = {CONF_SCAN_INTERVAL: 30, CONF_POWER_SENSOR: "sensor.hp_power"}


async def _setup_cop(
    hass: HomeAssistant, entry: MockConfigEntry, power: str = "2000"
) -> None:
    """Set up the entry with a power sensor."""
    hass.config_entries.async_update_entry(entry, options=COP_OPTIONS)
    hass.states.async_set("sensor.hp_power", power, {"unit_of_measurement": "W"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_cop_24h_divides_heat_by_electrical_energy(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Both energies are added up; the value needs 0.1 kWh of electricity."""
    await _setup_cop(hass, config_entry)
    assert state_of(hass, config_entry, "sensor", "cop_24h") == STATE_UNKNOWN

    # 2 kW for 150 s are 0.083 kWh: not enough yet
    for _ in range(5):
        await advance(hass, freezer, 30)
    assert state_of(hass, config_entry, "sensor", "cop_24h") == STATE_UNKNOWN

    for _ in range(3):
        await advance(hass, freezer, 30)
    state = hass.states.get(entity_id(hass, config_entry, "sensor", "cop_24h"))
    assert float(state.state) == pytest.approx(POWER / 2, abs=0.01)
    assert state.attributes["electrical_energy"] == pytest.approx(
        2 * 240 / 3600, abs=1e-3
    )
    assert state.attributes["thermal_energy"] == pytest.approx(
        POWER * 240 / 3600, abs=1e-3
    )
    assert state.attributes["state_class"] == "measurement"

    # half the electrical power from now on: the mean moves, it does not jump
    hass.states.async_set("sensor.hp_power", "1000", {"unit_of_measurement": "W"})
    await advance(hass, freezer, 30)
    await advance(hass, freezer, 30)
    electrical = (2000 * 240 + 1500 * 30 + 1000 * 30) / 3_600_000
    assert float(state_of(hass, config_entry, "sensor", "cop_24h")) == pytest.approx(
        POWER * 300 / 3600 / electrical, abs=0.01
    )


async def test_cop_24h_counts_defrost_and_standby(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Heat taken out of the water lowers the value, electricity always counts."""
    await _setup_cop(hass, config_entry)
    for _ in range(8):
        await advance(hass, freezer, 30)
    before = float(state_of(hass, config_entry, "sensor", "cop_24h"))

    # defrost: the outlet is colder than the inlet
    heat_pump.registers["discrete"][4] = 1
    heat_pump.registers["input"][3] = 250
    for _ in range(4):
        await advance(hass, freezer, 30)
    state = hass.states.get(entity_id(hass, config_entry, "sensor", "cop_24h"))
    assert float(state.state) < before
    # 240 s heating, 30 s with a mean of zero, 90 s of defrost
    assert state.attributes["thermal_energy"] == pytest.approx(
        POWER * (240 - 90) / 3600, abs=1e-3
    )
    assert state.attributes["electrical_energy"] == pytest.approx(
        2 * 360 / 3600, abs=1e-3
    )


async def test_cop_24h_skips_intervals_without_data(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Without a power value or without the heat pump nothing is counted."""
    await _setup_cop(hass, config_entry)
    for _ in range(8):
        await advance(hass, freezer, 30)
    sensor = entity_id(hass, config_entry, "sensor", "cop_24h")
    counted = dict(hass.states.get(sensor).attributes)

    # the power sensor has no value: neither heat nor electricity is added
    hass.states.async_set("sensor.hp_power", "unavailable")
    await advance(hass, freezer, 30)
    await advance(hass, freezer, 30)
    hass.states.async_set("sensor.hp_power", "2000", {"unit_of_measurement": "W"})
    await advance(hass, freezer, 30)
    attributes = hass.states.get(sensor).attributes
    assert attributes["thermal_energy"] == counted["thermal_energy"]
    assert attributes["electrical_energy"] == counted["electrical_energy"]

    # the heat pump does not answer for longer than the allowed gap
    heat_pump.respond = False
    await advance(hass, freezer, 30)
    await advance(hass, freezer, 60)
    assert hass.states.get(sensor).state == "unavailable"
    heat_pump.respond = True
    await advance(hass, freezer, 120)
    attributes = hass.states.get(sensor).attributes
    assert attributes["electrical_energy"] == counted["electrical_energy"]

    # the next complete interval counts again
    await advance(hass, freezer, 30)
    assert hass.states.get(sensor).attributes["electrical_energy"] == pytest.approx(
        counted["electrical_energy"] + 2 * 30 / 3600, abs=1e-3
    )


async def test_cop_24h_forgets_what_is_older_than_the_window(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """After 24 hours the energy of today no longer counts."""
    await _setup_cop(hass, config_entry)
    for _ in range(8):
        await advance(hass, freezer, 30)
    assert state_of(hass, config_entry, "sensor", "cop_24h") != STATE_UNKNOWN

    await advance(hass, freezer, 24 * 3600 + 600)
    state = hass.states.get(entity_id(hass, config_entry, "sensor", "cop_24h"))
    assert state.state == STATE_UNKNOWN
    assert state.attributes["hours_covered"] == 0


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        ("valid", "3.5"),
        ({"slots": [["x", 1, 2]]}, STATE_UNKNOWN),
        ({"other": 1}, STATE_UNKNOWN),
    ],
)
async def test_cop_24h_window_is_restored(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    stored,
    expected: str,
) -> None:
    """The window survives a restart; slots that are too old are dropped."""
    registry = er.async_get(hass)
    cop = registry.async_get_or_create(
        "sensor",
        "lg_therma_v",
        f"{config_entry.entry_id}_cop_24h",
        config_entry=config_entry,
    )
    slot = int(dt_util.utcnow().timestamp()) // 300
    if stored == "valid":
        stored = {"slots": [[slot - 400, 50.0, 1.0], [slot - 10, 7.0, 2.0]]}
    mock_restore_cache_with_extra_data(hass, [(State(cop.entity_id, "3.1"), stored)])
    await _setup_cop(hass, config_entry)

    state = hass.states.get(cop.entity_id)
    assert state.state == expected
    if expected != STATE_UNKNOWN:
        assert state.attributes["thermal_energy"] == 7.0
        assert state.attributes["electrical_energy"] == 2.0
        assert state.attributes["hours_covered"] == 0.1


async def test_cop_24h_window_is_stored(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """What is stored with the state can be read back as the same window."""
    await _setup_cop(hass, config_entry)
    for _ in range(8):
        await advance(hass, freezer, 30)
    sensor = hass.data[DATA_INSTANCES]["sensor"].get_entity(
        entity_id(hass, config_entry, "sensor", "cop_24h")
    )
    stored = sensor.extra_restore_state_data.as_dict()
    restored = CopWindowData.from_dict(stored)
    assert restored is not None
    assert sum(heat for heat, _ in restored.slots.values()) == pytest.approx(
        POWER * 240 / 3600, abs=1e-4
    )
    assert sum(el for _, el in restored.slots.values()) == pytest.approx(
        2 * 240 / 3600, abs=1e-4
    )


async def test_cop_sensor_only_with_power_sensor(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """No power sensor, no COP entity; removing the sensor removes the entity."""
    registry = er.async_get(hass)
    unique_id = f"{config_entry.entry_id}_cop"
    unique_id_24h = f"{config_entry.entry_id}_cop_24h"

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id) is None
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id_24h) is None

    hass.states.async_set("sensor.hp_power", "2000", {"unit_of_measurement": "W"})
    hass.config_entries.async_update_entry(
        config_entry,
        options={CONF_SCAN_INTERVAL: 30, CONF_POWER_SENSOR: "sensor.hp_power"},
    )
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id)
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id_24h)

    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SCAN_INTERVAL: 30}
    )
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id) is None
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id_24h) is None


async def test_heater_status_and_energy_state(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """Every heater has its own address and the energy state is a text."""
    heat_pump.registers["discrete"].update({10: 1, 11: 0, 12: 1})
    heat_pump.registers["holding"][9] = 2
    await _setup_with(hass, config_entry)
    for key, expected in (
        ("backup_heater_step1", "on"),
        ("backup_heater_step2", "off"),
        ("dhw_booster_heater", "on"),
    ):
        assert state_of(hass, config_entry, "binary_sensor", key) == expected
    assert state_of(hass, config_entry, "sensor", "energy_state") == "normal"
    assert heat_pump.writes == []


async def test_flow_status_makes_no_statement(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The flow status is not confirmed: it is never shown as a problem."""
    registry = er.async_get(hass)
    entry = registry.async_get(
        entity_id(hass, loaded_entry, "binary_sensor", "water_flow_status")
    )
    assert entry.original_device_class is None
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_disabled_by_default_entities(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Rarely used and less certain values are created disabled."""
    registry = er.async_get(hass)
    for platform, key in (
        ("sensor", "suction_temperature"),
        ("sensor", "refrigerant_high_pressure"),
        ("sensor", "circuit2_flow_temperature"),
        ("binary_sensor", "external_pump"),
        ("binary_sensor", "dhw_tank_heater"),
        ("binary_sensor", "solar_pump"),
        ("sensor", "energy_state_input"),
    ):
        entry = registry.async_get(entity_id(hass, loaded_entry, platform, key))
        assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    for platform, key in (
        ("sensor", "outdoor_temperature"),
        ("sensor", "thermal_energy"),
        ("binary_sensor", "defrost"),
    ):
        entry = registry.async_get(entity_id(hass, loaded_entry, platform, key))
        assert entry.disabled_by is None


async def _setup_with(
    hass: HomeAssistant, entry: MockConfigEntry, **options: object
) -> None:
    """Set up the entry with additional options."""
    hass.config_entries.async_update_entry(
        entry, options={CONF_SCAN_INTERVAL: 30, **options}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_zero_flow_and_pressure_are_unknown_while_the_pump_runs(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A unit that does not provide flow and pressure shows no false 0."""
    heat_pump.registers["input"].update({8: 0, 13: 0})
    await _setup_with(hass, config_entry)
    await advance(hass, freezer, 30)
    for key in (
        "flow_rate",
        "water_pressure",
        "thermal_power",
        "thermal_energy",
        "extracted_energy",
    ):
        assert state_of(hass, config_entry, "sensor", key) == STATE_UNKNOWN
    # the pump itself is reported
    assert state_of(hass, config_entry, "binary_sensor", "water_pump") == "on"

    # with the pump off, 0 l/min is a real value
    heat_pump.registers["discrete"][1] = 0
    await advance(hass, freezer, 30)
    assert state_of(hass, config_entry, "binary_sensor", "water_pump") == "off"
    assert float(state_of(hass, config_entry, "sensor", "flow_rate")) == 0
    assert float(state_of(hass, config_entry, "sensor", "thermal_power")) == 0


async def test_energy_counter_keeps_its_value_without_flow(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A counter that already has a value never becomes unknown."""
    await advance(hass, freezer, 30)
    before = state_of(hass, loaded_entry, "sensor", "thermal_energy")
    assert float(before) > 0
    heat_pump.registers["input"][8] = 0
    await advance(hass, freezer, 30)
    assert state_of(hass, loaded_entry, "sensor", "thermal_power") == STATE_UNKNOWN
    assert state_of(hass, loaded_entry, "sensor", "thermal_energy") == before


async def test_fixed_flow_rate(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The fixed flow rate counts while the pump runs, and only then."""
    heat_pump.registers["input"][8] = 0
    await _setup_with(hass, config_entry, **{CONF_FIXED_FLOW_RATE: 20.0})
    assert float(
        state_of(hass, config_entry, "sensor", "thermal_power")
    ) == pytest.approx(POWER, abs=1e-3)
    # the entity keeps showing what the heat pump reports
    assert state_of(hass, config_entry, "sensor", "flow_rate") == STATE_UNKNOWN

    await advance(hass, freezer, 30)
    assert float(
        state_of(hass, config_entry, "sensor", "thermal_energy")
    ) == pytest.approx(POWER * 30 / 3600, abs=1e-4)

    heat_pump.registers["discrete"][1] = 0
    await advance(hass, freezer, 30)
    assert float(state_of(hass, config_entry, "sensor", "thermal_power")) == 0

    # pump state not readable: no guess
    heat_pump.illegal.add(("discrete", 1))
    await advance(hass, freezer, 30)
    assert state_of(hass, config_entry, "sensor", "thermal_power") == STATE_UNKNOWN


@pytest.mark.parametrize(
    ("flow_state", "unit", "expected"),
    [
        ("20", "L/min", POWER),
        ("1.2", "m³/h", POWER),
        ("0", "L/min", 0),
        ("-3", "L/min", None),
        ("nan", "L/min", None),
        ("abc", "L/min", None),
        ("unavailable", "L/min", None),
        ("20", "bar", None),
        ("20", None, None),
    ],
)
async def test_external_flow_sensor(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    flow_state: str,
    unit: str | None,
    expected: float | None,
) -> None:
    """The external sensor replaces the heat pump's value, also if it is invalid."""
    attributes = {"unit_of_measurement": unit} if unit else {}
    hass.states.async_set("sensor.flow", flow_state, attributes)
    await _setup_with(hass, config_entry, **{CONF_FLOW_SENSOR: "sensor.flow"})
    state = state_of(hass, config_entry, "sensor", "thermal_power")
    if expected is None:
        assert state == STATE_UNKNOWN
    else:
        assert float(state) == pytest.approx(expected, abs=1e-3)


async def test_missing_external_flow_sensor(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """A flow sensor that does not exist gives no thermal power."""
    await _setup_with(hass, config_entry, **{CONF_FLOW_SENSOR: "sensor.gone"})
    assert state_of(hass, config_entry, "sensor", "thermal_power") == STATE_UNKNOWN


async def test_values_of_the_refrigerant_circuit_and_missing_room_sensor(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Input 16, 17, 20 and 21 are temperatures; -56 °C is no room temperature."""
    heat_pump.registers["input"].update(
        {10: 0x10000 - 560, 16: 340, 17: 380, 20: 10, 21: 0x10000 - 15}
    )
    await loaded_entry.runtime_data.async_refresh()
    values = loaded_entry.runtime_data.data.values
    assert values["circuit2_room_temperature"] is None
    assert values["refrigerant_pipe_inlet_temperature"] == 34.0
    assert values["refrigerant_pipe_outlet_temperature"] == 38.0
    assert values["evaporator_inlet_temperature"] == 1.0
    assert values["evaporator_outlet_temperature"] == -1.5
