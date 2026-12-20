"""Tests for the calculated sensors: thermal power, energy counters and COP."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from custom_components.lg_therma_v.const import CONF_POWER_SENSOR, CONF_SCAN_INTERVAL
from custom_components.lg_therma_v.coordinator import thermal_power_kw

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


async def test_cop_sensor_only_with_power_sensor(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """No power sensor, no COP entity; removing the sensor removes the entity."""
    registry = er.async_get(hass)
    unique_id = f"{config_entry.entry_id}_cop"

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id) is None

    hass.states.async_set("sensor.hp_power", "2000", {"unit_of_measurement": "W"})
    hass.config_entries.async_update_entry(
        config_entry,
        options={CONF_SCAN_INTERVAL: 30, CONF_POWER_SENSOR: "sensor.hp_power"},
    )
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id)

    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SCAN_INTERVAL: 30}
    )
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", "lg_therma_v", unique_id) is None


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
