"""Tests for writing: switches, set points, operating mode and climate."""

from __future__ import annotations

import asyncio
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lg_therma_v.client import ThermaVClient, ThermaVClosedError
from custom_components.lg_therma_v.const import (
    CONF_ALLOW_WRITE,
    CONF_CLIMATE,
    CONF_EXPERIMENTAL_SETPOINTS,
    CONF_SCAN_INTERVAL,
    CONF_SETPOINT_INTERVAL,
    CONF_SETPOINT_MIN_CHANGE,
    DOMAIN,
)
from custom_components.lg_therma_v.coordinator import DATA_SETPOINT_WRITES
from custom_components.lg_therma_v.diagnostics import async_get_config_entry_diagnostics
from custom_components.lg_therma_v.profiles import RegisterType

from .common import advance, entity_id, state_of
from .conftest import FakeHeatPump
from .test_read_only import SETTINGS

SWITCHES = {CONF_SCAN_INTERVAL: 30, CONF_ALLOW_WRITE: True}
SETPOINTS = {**SWITCHES, CONF_EXPERIMENTAL_SETPOINTS: True}
CLIMATE = {**SETPOINTS, CONF_CLIMATE: True}

TARGET = "target_temperature_circuit1"


async def _set_options(
    hass: HomeAssistant, entry: MockConfigEntry, options: dict[str, Any]
) -> None:
    """Change the options and reload, like the options flow does."""
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


def _has_entity(
    hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str
) -> bool:
    registry = er.async_get(hass)
    return (
        registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
        is not None
    )


async def _set_number(
    hass: HomeAssistant, entry: MockConfigEntry, key: str, value: float
) -> None:
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id(hass, entry, "number", key), "value": value},
        blocking=True,
    )


def _write_issues(hass: HomeAssistant) -> dict[str, ir.IssueEntry]:
    return {
        issue_id: issue
        for (domain, issue_id), issue in ir.async_get(hass).issues.items()
        if domain == DOMAIN
    }


# ---- Switches ----


async def test_write_access_turns_coils_into_switches(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """With write access the three coils are switches, nothing else changes."""
    for key in ("heating_cooling_enabled", "dhw_enabled", "silent_mode"):
        assert _has_entity(hass, loaded_entry, "binary_sensor", key)

    await _set_options(hass, loaded_entry, SWITCHES)

    for key in ("heating_cooling_enabled", "dhw_enabled", "silent_mode"):
        assert _has_entity(hass, loaded_entry, "switch", key)
        # the binary sensor of the same coil is gone: one entity per value
        assert not _has_entity(hass, loaded_entry, "binary_sensor", key)
    assert state_of(hass, loaded_entry, "switch", "heating_cooling_enabled") == "on"
    assert state_of(hass, loaded_entry, "switch", "silent_mode") == "off"
    # discrete inputs stay binary sensors
    assert _has_entity(hass, loaded_entry, "binary_sensor", "compressor")
    # set points stay read-only sensors
    assert _has_entity(hass, loaded_entry, "sensor", TARGET)
    assert not _has_entity(hass, loaded_entry, "number", TARGET)
    assert not _has_entity(hass, loaded_entry, "select", "operation_mode")
    assert not _has_entity(hass, loaded_entry, "climate", "circuit1")
    # only the coils may be written
    assert loaded_entry.runtime_data.client.writable == {
        (RegisterType.COIL, 0),
        (RegisterType.COIL, 1),
        (RegisterType.COIL, 2),
    }
    assert heat_pump.writes == []
    diagnostics = await async_get_config_entry_diagnostics(hass, loaded_entry)
    assert diagnostics["write"]["writable"] == ["coil 0", "coil 1", "coil 2"]

    # switching write access off brings the binary sensors back
    await _set_options(hass, loaded_entry, {CONF_SCAN_INTERVAL: 30})
    for key in ("heating_cooling_enabled", "dhw_enabled", "silent_mode"):
        assert _has_entity(hass, loaded_entry, "binary_sensor", key)
        assert not _has_entity(hass, loaded_entry, "switch", key)
    assert loaded_entry.runtime_data.client.writable == frozenset()


async def test_switch_writes_and_reads_back(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """A switch writes its coil, reads it back and shows the new state at once."""
    await _set_options(hass, loaded_entry, SWITCHES)
    switch = entity_id(hass, loaded_entry, "switch", "silent_mode")
    heat_pump.reads.clear()

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch}, blocking=True
    )
    assert heat_pump.writes == [("coil", 2, 1, 1)]
    # exactly one read: the read-back of the coil that was written
    assert heat_pump.reads == [("coil", 2, 1, 1)]
    assert hass.states.get(switch).state == "on"

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": switch}, blocking=True
    )
    assert heat_pump.writes[-1] == ("coil", 2, 0, 1)
    assert hass.states.get(switch).state == "off"
    assert heat_pump.registers["coil"][2] == 0
    assert _write_issues(hass) == {}


async def test_write_uses_the_configured_slave_id(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """Writes and read-backs go to the slave ID of the entry."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, "slave_id": 7}, options=SWITCHES
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    heat_pump.reads.clear()
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": entity_id(hass, config_entry, "switch", "dhw_enabled")},
        blocking=True,
    )
    assert heat_pump.writes == [("coil", 1, 0, 7)]
    assert heat_pump.reads == [("coil", 1, 1, 7)]


# ---- Read-back check ----


async def test_read_back_mismatch_raises_and_creates_repair_issue(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """If the heat pump keeps the old value: error, repair issue, old state."""
    await _set_options(hass, loaded_entry, SWITCHES)
    switch = entity_id(hass, loaded_entry, "switch", "dhw_enabled")
    heat_pump.write_ignored.add(("coil", 1))
    heat_pump.reads.clear()

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch", "turn_off", {"entity_id": switch}, blocking=True
        )
    assert err.value.translation_key == "write_mismatch"
    assert err.value.translation_placeholders == {
        "register": "coil 1",
        "expected": "0",
        "actual": "1",
    }
    # written once, read back twice (second try after a longer wait)
    assert heat_pump.writes == [("coil", 1, 0, 1)]
    assert heat_pump.reads == [("coil", 1, 1, 1), ("coil", 1, 1, 1)]
    assert hass.states.get(switch).state == "on"

    issues = _write_issues(hass)
    issue = issues[f"write_{loaded_entry.entry_id}_coil_1"]
    assert issue.translation_key == "write_mismatch"
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_fixable is False
    assert issue.translation_placeholders == {
        "name": "LG Therma V",
        "register": "coil 1",
        "expected": "0",
        "actual": "1",
    }

    # the next successful write of the same coil removes the issue
    heat_pump.write_ignored.clear()
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": switch}, blocking=True
    )
    assert hass.states.get(switch).state == "off"
    assert _write_issues(hass) == {}


async def test_read_back_accepts_a_value_that_arrives_late(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """A value that only shows up at the second read-back is fine."""
    await _set_options(hass, loaded_entry, SWITCHES)
    switch = entity_id(hass, loaded_entry, "switch", "silent_mode")
    heat_pump.write_lag = 1
    heat_pump.reads.clear()
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch}, blocking=True
    )
    assert len(heat_pump.reads) == 2
    assert hass.states.get(switch).state == "on"
    assert _write_issues(hass) == {}


async def test_rejected_write_raises_and_creates_repair_issue(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """A Modbus exception on a write: error, repair issue, no read-back."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    select = entity_id(hass, loaded_entry, "select", "operation_mode")
    heat_pump.write_reject["holding", 0] = 3
    heat_pump.reads.clear()

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": select, "option": "cool"},
            blocking=True,
        )
    assert err.value.translation_key == "write_rejected"
    assert err.value.translation_placeholders == {"register": "holding 0", "code": "3"}
    assert heat_pump.writes == [("holding", 0, 0, 1)]
    assert heat_pump.reads == []
    assert hass.states.get(select).state == "heat"
    issue = _write_issues(hass)[f"write_{loaded_entry.entry_id}_holding_0"]
    assert issue.translation_key == "write_rejected"

    # switching the set points off removes the issue of the holding register
    await _set_options(hass, loaded_entry, SWITCHES)
    assert _write_issues(hass) == {}


async def test_write_without_answer_raises_without_repair_issue(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """No answer is a connection problem, not a finding about the register."""
    await _set_options(hass, loaded_entry, SWITCHES)
    switch = entity_id(hass, loaded_entry, "switch", "silent_mode")
    heat_pump.write_respond = False
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": switch}, blocking=True
        )
    assert err.value.translation_key == "write_failed"
    assert hass.states.get(switch).state == "off"
    assert _write_issues(hass) == {}


async def test_removing_the_entry_removes_issues_and_write_lock(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Nothing of a removed heat pump is left behind."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    await _set_number(hass, loaded_entry, TARGET, 38)
    heat_pump.write_ignored.add(("coil", 2))
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": entity_id(hass, loaded_entry, "switch", "silent_mode")},
            blocking=True,
        )
    assert _write_issues(hass)
    assert loaded_entry.entry_id in hass.data[DATA_SETPOINT_WRITES]

    await hass.config_entries.async_remove(loaded_entry.entry_id)
    await hass.async_block_till_done()
    assert _write_issues(hass) == {}
    assert loaded_entry.entry_id not in hass.data[DATA_SETPOINT_WRITES]


# ---- Set points ----


async def test_set_points_become_numbers_and_select(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The experimental set points replace the sensors of the same registers."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    for key in (TARGET, "auto_mode_offset_circuit1", "dhw_target_temperature"):
        assert _has_entity(hass, loaded_entry, "number", key)
        assert not _has_entity(hass, loaded_entry, "sensor", key)
    assert _has_entity(hass, loaded_entry, "select", "operation_mode")
    assert not _has_entity(hass, loaded_entry, "sensor", "operation_mode")
    # registers without a write definition stay sensors
    assert _has_entity(hass, loaded_entry, "sensor", "control_method")
    assert _has_entity(hass, loaded_entry, "select", "energy_state")
    assert not _has_entity(hass, loaded_entry, "sensor", "energy_state")
    # the climate entity is a separate choice
    assert not _has_entity(hass, loaded_entry, "climate", "circuit1")

    target = hass.states.get(entity_id(hass, loaded_entry, "number", TARGET))
    assert target.state == "35.0"
    assert target.attributes["min"] == 30
    assert target.attributes["max"] == 50
    assert target.attributes["step"] == 1
    assert target.attributes["mode"] == "box"
    assert target.attributes["unit_of_measurement"] == "°C"
    offset = hass.states.get(
        entity_id(hass, loaded_entry, "number", "auto_mode_offset_circuit1")
    )
    assert offset.state == "-2"
    assert (offset.attributes["min"], offset.attributes["max"]) == (-5, 5)
    dhw = hass.states.get(
        entity_id(hass, loaded_entry, "number", "dhw_target_temperature")
    )
    assert (dhw.attributes["min"], dhw.attributes["max"]) == (40, 60)
    select = hass.states.get(entity_id(hass, loaded_entry, "select", "operation_mode"))
    assert select.state == "heat"
    assert select.attributes["options"] == ["cool", "auto", "heat"]
    assert heat_pump.writes == []

    # back to switches only: sensors return, numbers and select go
    await _set_options(hass, loaded_entry, SWITCHES)
    assert _has_entity(hass, loaded_entry, "sensor", TARGET)
    assert not _has_entity(hass, loaded_entry, "number", TARGET)
    assert _has_entity(hass, loaded_entry, "sensor", "operation_mode")
    assert not _has_entity(hass, loaded_entry, "select", "operation_mode")


async def test_set_point_is_scaled_written_and_read_back(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """38 °C is written as 380 and shown at once."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    heat_pump.reads.clear()
    await _set_number(hass, loaded_entry, TARGET, 38)
    assert heat_pump.writes == [("holding", 2, 380, 1)]
    assert heat_pump.reads == [("holding", 2, 1, 1)]
    assert state_of(hass, loaded_entry, "number", TARGET) == "38.0"


async def test_negative_set_point_is_written_as_twos_complement(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """An offset of -4 K is written as 65532."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    await _set_number(hass, loaded_entry, "auto_mode_offset_circuit1", -4)
    assert heat_pump.writes == [("holding", 4, 65532, 1)]
    assert state_of(hass, loaded_entry, "number", "auto_mode_offset_circuit1") == "-4"


@pytest.mark.parametrize("value", [29, 51, 20, 65, -5])
async def test_set_point_outside_the_limits_is_never_written(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    value: float,
) -> None:
    """Values outside 30 to 50 °C are refused by the entity and the coordinator."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    with pytest.raises(ServiceValidationError):
        await _set_number(hass, loaded_entry, TARGET, value)

    coordinator = loaded_entry.runtime_data
    definition = next(d for d in coordinator.profile.numbers if d.key == TARGET)
    with pytest.raises(ServiceValidationError) as err:
        await coordinator.async_write_number(definition, value)
    assert err.value.translation_key == "setpoint_out_of_range"
    assert heat_pump.writes == []


async def test_limits_follow_the_control_method(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """With room air control the register holds a room set point: 16 to 30 °C."""
    heat_pump.registers["holding"][1] = 2  # room air
    heat_pump.registers["holding"][2] = 210
    await _set_options(hass, loaded_entry, SETPOINTS)
    target = hass.states.get(entity_id(hass, loaded_entry, "number", TARGET))
    assert (target.attributes["min"], target.attributes["max"]) == (16, 30)

    await _set_number(hass, loaded_entry, TARGET, 23)
    assert heat_pump.writes == [("holding", 2, 230, 1)]
    with pytest.raises(ServiceValidationError):
        await _set_number(hass, loaded_entry, TARGET, 35)
    assert len(heat_pump.writes) == 1


async def test_same_value_is_not_written_again(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Setting the value the heat pump already has does nothing."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    await _set_number(hass, loaded_entry, TARGET, 35)
    assert heat_pump.writes == []
    # and it does not start the write lock
    await _set_number(hass, loaded_entry, TARGET, 37)
    assert heat_pump.writes == [("holding", 2, 370, 1)]


async def test_change_below_the_minimum_is_refused(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """A change of less than 1 K (default) is not written."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    with pytest.raises(ServiceValidationError) as err:
        await _set_number(hass, loaded_entry, TARGET, 35.5)
    assert err.value.translation_key == "setpoint_change_too_small"
    assert err.value.translation_placeholders == {"current": "35", "min_change": "1"}
    assert heat_pump.writes == []

    # exactly the minimum change is written
    await _set_number(hass, loaded_entry, TARGET, 36)
    assert heat_pump.writes == [("holding", 2, 360, 1)]


async def test_minimum_change_is_configurable(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """With a minimum change of 2 K, 1 K is refused and 2 K is written."""
    await _set_options(hass, loaded_entry, {**SETPOINTS, CONF_SETPOINT_MIN_CHANGE: 2})
    with pytest.raises(ServiceValidationError):
        await _set_number(hass, loaded_entry, TARGET, 36)
    assert heat_pump.writes == []
    await _set_number(hass, loaded_entry, TARGET, 37)
    assert heat_pump.writes == [("holding", 2, 370, 1)]


async def test_write_lock_between_two_writes_of_a_set_point(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A set point is written at most once in 15 minutes (default)."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    await _set_number(hass, loaded_entry, TARGET, 38)
    assert heat_pump.writes == [("holding", 2, 380, 1)]

    with pytest.raises(ServiceValidationError) as err:
        await _set_number(hass, loaded_entry, TARGET, 41)
    assert err.value.translation_key == "setpoint_locked"
    assert err.value.translation_placeholders["minutes"] == "15"

    # the lock is per register: another set point can be written
    await _set_number(hass, loaded_entry, "dhw_target_temperature", 50)
    assert heat_pump.writes[-1] == ("holding", 8, 500, 1)

    # one second before the 15 minutes are over it is still locked
    await advance(hass, freezer, 15 * 60 - 1)
    with pytest.raises(ServiceValidationError):
        await _set_number(hass, loaded_entry, TARGET, 41)
    assert len(heat_pump.writes) == 2

    await advance(hass, freezer, 1)
    await _set_number(hass, loaded_entry, TARGET, 41)
    assert heat_pump.writes[-1] == ("holding", 2, 410, 1)
    assert state_of(hass, loaded_entry, "number", TARGET) == "41.0"


async def test_write_lock_survives_a_reload_and_is_configurable(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Changing the options does not reset the lock; a shorter time applies."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    await _set_number(hass, loaded_entry, TARGET, 38)

    await _set_options(hass, loaded_entry, {**SETPOINTS, CONF_SETPOINT_INTERVAL: 5})
    with pytest.raises(ServiceValidationError) as err:
        await _set_number(hass, loaded_entry, TARGET, 41)
    assert err.value.translation_placeholders["minutes"] == "5"

    await advance(hass, freezer, 5 * 60)
    await _set_number(hass, loaded_entry, TARGET, 41)
    assert heat_pump.writes == [("holding", 2, 380, 1), ("holding", 2, 410, 1)]


async def test_failed_set_point_write_also_starts_the_lock(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """A write the heat pump did not accept is not repeated right away."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    heat_pump.write_ignored.add(("holding", 2))
    with pytest.raises(HomeAssistantError) as err:
        await _set_number(hass, loaded_entry, TARGET, 38)
    assert err.value.translation_key == "write_mismatch"
    assert state_of(hass, loaded_entry, "number", TARGET) == "35.0"

    with pytest.raises(ServiceValidationError) as locked:
        await _set_number(hass, loaded_entry, TARGET, 38)
    assert locked.value.translation_key == "setpoint_locked"
    assert heat_pump.writes == [("holding", 2, 380, 1)]


async def test_select_writes_the_operating_mode(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The options are written as 0 (cool), 3 (auto) and 4 (heat)."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    select = entity_id(hass, loaded_entry, "select", "operation_mode")
    for option, raw in (("auto", 3), ("cool", 0), ("heat", 4)):
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": select, "option": option},
            blocking=True,
        )
        assert heat_pump.writes[-1] == ("holding", 0, raw, 1)
        assert hass.states.get(select).state == option

    coordinator = loaded_entry.runtime_data
    with pytest.raises(ServiceValidationError) as err:
        await coordinator.async_write_select(coordinator.profile.selects[0], "dry")
    assert err.value.translation_key == "invalid_option"
    assert len(heat_pump.writes) == 3


async def test_select_writes_the_energy_state(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The energy state is written as the raw value of the LG manual."""
    await _set_options(hass, loaded_entry, SETPOINTS)
    select = entity_id(hass, loaded_entry, "select", "energy_state")
    assert len(hass.states.get(select).attributes["options"]) == 9
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": select, "option": "on_recommendation"},
        blocking=True,
    )
    assert heat_pump.registers["holding"][9] == 3
    assert len(heat_pump.writes) == 1
    assert hass.states.get(select).state == "on_recommendation"


async def test_select_is_unknown_for_a_value_outside_the_profile(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """A raw value the profile does not know is shown as unknown."""
    heat_pump.registers["holding"][0] = 9
    await _set_options(hass, loaded_entry, SETPOINTS)
    assert state_of(hass, loaded_entry, "select", "operation_mode") == "unknown"


# ---- Climate ----


async def test_climate_shows_the_circuit(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The climate entity combines on/off, mode, set point and temperatures."""
    await _set_options(hass, loaded_entry, CLIMATE)
    climate = entity_id(hass, loaded_entry, "climate", "circuit1")
    state = hass.states.get(climate)
    assert state.state == "heat"
    assert state.attributes["hvac_modes"] == ["off", "heat", "cool", "auto"]
    assert state.attributes["hvac_action"] == "heating"
    # water outlet control: the current temperature is the outlet temperature
    assert state.attributes["current_temperature"] == 35.2
    assert state.attributes["temperature"] == 35.0
    assert state.attributes["min_temp"] == 30
    assert state.attributes["max_temp"] == 50
    assert state.attributes["target_temp_step"] == 1
    # numbers, select and switches exist next to it
    assert _has_entity(hass, loaded_entry, "number", TARGET)
    assert _has_entity(hass, loaded_entry, "switch", "heating_cooling_enabled")

    heat_pump.registers["discrete"][4] = 1  # defrost
    await advance(hass, freezer, 30)
    assert hass.states.get(climate).attributes["hvac_action"] == "defrosting"

    heat_pump.registers["discrete"][4] = 0
    heat_pump.registers["input"][1] = 0  # standby
    await advance(hass, freezer, 30)
    assert hass.states.get(climate).attributes["hvac_action"] == "idle"

    heat_pump.registers["input"][1] = 1  # cooling
    heat_pump.registers["holding"][0] = 0
    heat_pump.registers["holding"][1] = 2  # room air control
    heat_pump.registers["holding"][2] = 220
    await advance(hass, freezer, 30)
    state = hass.states.get(climate)
    assert state.state == "cool"
    assert state.attributes["hvac_action"] == "cooling"
    assert state.attributes["current_temperature"] == 21.5
    assert (state.attributes["min_temp"], state.attributes["max_temp"]) == (16, 30)

    heat_pump.registers["coil"][0] = 0
    await advance(hass, freezer, 30)
    state = hass.states.get(climate)
    assert state.state == "off"
    assert state.attributes["hvac_action"] == "off"
    assert heat_pump.writes == []


async def test_climate_writes_through_switch_select_and_number(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Every action of the climate entity is a verified write of one register."""
    await _set_options(hass, loaded_entry, CLIMATE)
    climate = entity_id(hass, loaded_entry, "climate", "circuit1")

    async def call(service: str, **data: Any) -> None:
        await hass.services.async_call(
            "climate", service, {"entity_id": climate, **data}, blocking=True
        )

    # already heating and on: nothing to write
    await call("set_hvac_mode", hvac_mode="heat")
    await call("turn_on")
    assert heat_pump.writes == []

    await call("set_hvac_mode", hvac_mode="off")
    assert heat_pump.writes == [("coil", 0, 0, 1)]
    assert hass.states.get(climate).state == "off"
    await call("turn_off")
    assert len(heat_pump.writes) == 1

    # another mode while off: select the mode, then switch on
    await call("set_hvac_mode", hvac_mode="auto")
    assert heat_pump.writes[1:] == [("holding", 0, 3, 1), ("coil", 0, 1, 1)]
    assert hass.states.get(climate).state == "auto"

    await call("set_temperature", temperature=40)
    assert heat_pump.writes[-1] == ("holding", 2, 400, 1)
    assert hass.states.get(climate).attributes["temperature"] == 40.0

    # the write lock of the set point applies to the climate entity as well
    with pytest.raises(ServiceValidationError) as err:
        await call("set_temperature", temperature=45)
    assert err.value.translation_key == "setpoint_locked"
    # and so do the limits
    with pytest.raises(ServiceValidationError):
        await call("set_temperature", temperature=55)
    assert len(heat_pump.writes) == 4

    await call("turn_off")
    await call("set_temperature", temperature=40, hvac_mode="heat")
    assert heat_pump.writes[4:] == [
        ("coil", 0, 0, 1),
        ("holding", 0, 4, 1),
        ("coil", 0, 1, 1),
    ]


async def test_climate_is_removed_when_switched_off(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The climate entity only exists while its option is on."""
    await _set_options(hass, loaded_entry, CLIMATE)
    assert _has_entity(hass, loaded_entry, "climate", "circuit1")
    await _set_options(hass, loaded_entry, SETPOINTS)
    assert not _has_entity(hass, loaded_entry, "climate", "circuit1")
    assert _has_entity(hass, loaded_entry, "number", TARGET)


async def test_climate_is_unavailable_without_its_registers(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Without the set point register the climate entity is unavailable."""
    heat_pump.illegal.add(("holding", 2))
    await _set_options(hass, loaded_entry, CLIMATE)
    assert state_of(hass, loaded_entry, "climate", "circuit1") == "unavailable"
    assert state_of(hass, loaded_entry, "number", TARGET) == "unavailable"


# ---- Client ----


async def test_client_rejects_invalid_values(heat_pump: FakeHeatPump) -> None:
    """Values that do not fit a coil or a 16 bit register are never sent."""
    client = ThermaVClient(
        SETTINGS,
        writable=frozenset({(RegisterType.COIL, 0), (RegisterType.HOLDING, 2)}),
    )
    for register_type, address, value in (
        (RegisterType.COIL, 0, 2),
        (RegisterType.COIL, 0, -1),
        (RegisterType.HOLDING, 2, -1),
        (RegisterType.HOLDING, 2, 65536),
    ):
        with pytest.raises(ValueError, match="Invalid"):
            await client.async_write(register_type, address, value)
    assert heat_pump.writes == []


async def test_write_and_poll_never_overlap(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """A write with its read-back and a poll cycle run one request at a time."""
    await _set_options(hass, loaded_entry, SWITCHES)
    coordinator = loaded_entry.runtime_data
    heat_pump.max_in_flight = 0
    await asyncio.gather(
        coordinator.async_write_switch(coordinator.profile.switches[2], True),
        coordinator.async_refresh(),
        coordinator.async_write_switch(coordinator.profile.switches[1], False),
    )
    assert heat_pump.max_in_flight == 1
    assert heat_pump.writes == [("coil", 2, 1, 1), ("coil", 1, 0, 1)]


async def _let_tasks_run() -> None:
    """Give tasks that were just created the chance to run as far as they can."""
    for _ in range(50):
        await asyncio.sleep(0)


async def _wait_until_on_the_bus(heat_pump: FakeHeatPump) -> None:
    """Wait until one request is held at the gate of the fake heat pump."""
    for _ in range(1000):
        if heat_pump.in_flight:
            break
        await asyncio.sleep(0)
    if not heat_pump.in_flight:
        # never leave tasks behind that wait at the gate
        heat_pump.gate.set()
    assert heat_pump.in_flight == 1


async def test_number_and_climate_cannot_both_write_the_set_point(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Two calls at the same moment are one write: the lock is per register."""
    await _set_options(hass, loaded_entry, CLIMATE)
    heat_pump.gate = asyncio.Event()
    number = hass.async_create_task(_set_number(hass, loaded_entry, TARGET, 45))
    await _wait_until_on_the_bus(heat_pump)
    climate = hass.async_create_task(
        hass.services.async_call(
            "climate",
            "set_temperature",
            {
                "entity_id": entity_id(hass, loaded_entry, "climate", "circuit1"),
                "temperature": 43,
            },
            blocking=True,
        )
    )
    await _let_tasks_run()
    # the first write is on the bus, the second call waits for it
    in_flight = heat_pump.in_flight

    heat_pump.gate.set()
    results = await asyncio.gather(number, climate, return_exceptions=True)
    assert in_flight == 1
    assert results[0] is None
    assert isinstance(results[1], ServiceValidationError)
    assert results[1].translation_key == "setpoint_locked"
    assert heat_pump.writes == [("holding", 2, 450, 1)]
    assert heat_pump.registers["holding"][2] == 450


async def test_second_call_is_checked_against_the_result_of_the_first(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The minimum change is compared with the value that was just written."""
    await _set_options(hass, loaded_entry, {**SETPOINTS, CONF_SETPOINT_INTERVAL: 1})
    coordinator = loaded_entry.runtime_data
    definition = next(d for d in coordinator.profile.numbers if d.key == TARGET)
    heat_pump.gate = asyncio.Event()
    first = hass.async_create_task(coordinator.async_write_number(definition, 45))
    await _wait_until_on_the_bus(heat_pump)
    second = hass.async_create_task(coordinator.async_write_number(definition, 45.5))
    third = hass.async_create_task(coordinator.async_write_number(definition, 45))
    await _let_tasks_run()
    heat_pump.gate.set()
    results = await asyncio.gather(first, second, third, return_exceptions=True)
    assert results[0] is None
    # 45.5 is only 0.5 K away from the 45 that is now set
    assert isinstance(results[1], ServiceValidationError)
    assert results[1].translation_key == "setpoint_change_too_small"
    # the same value again is simply nothing to do
    assert results[2] is None
    assert heat_pump.writes == [("holding", 2, 450, 1)]


async def test_closed_client_never_connects_again(heat_pump: FakeHeatPump) -> None:
    """After closing, reads and writes fail instead of opening a connection."""
    client = ThermaVClient(SETTINGS, writable=frozenset({(RegisterType.COIL, 0)}))
    assert await client.async_read(RegisterType.INPUT, 3) == [352]
    await client.async_close()
    heat_pump.reads.clear()

    with pytest.raises(ThermaVClosedError):
        await client.async_read(RegisterType.INPUT, 3)
    with pytest.raises(ThermaVClosedError):
        await client.async_write(RegisterType.COIL, 0, 0)
    assert heat_pump.reads == []
    assert heat_pump.writes == []
    assert len(heat_pump.clients) == 1
    assert heat_pump.clients[0].closed
    # closing twice is harmless
    await client.async_close()


async def test_requests_waiting_for_a_closed_client_are_not_sent(
    hass: HomeAssistant, heat_pump: FakeHeatPump
) -> None:
    """Only the request on the bus finishes; everything queued is dropped."""
    client = ThermaVClient(SETTINGS, writable=frozenset({(RegisterType.COIL, 0)}))
    heat_pump.gate = asyncio.Event()
    in_flight = hass.async_create_task(client.async_write(RegisterType.COIL, 0, 0))
    await _wait_until_on_the_bus(heat_pump)
    queued_write = hass.async_create_task(client.async_write(RegisterType.COIL, 0, 1))
    queued_read = hass.async_create_task(client.async_read(RegisterType.INPUT, 3))
    await _let_tasks_run()
    closing = hass.async_create_task(client.async_close())
    await _let_tasks_run()

    heat_pump.gate.set()
    results = await asyncio.gather(
        in_flight, queued_write, queued_read, closing, return_exceptions=True
    )
    assert results[0] is None
    assert isinstance(results[1], ThermaVClosedError)
    assert isinstance(results[2], ThermaVClosedError)
    assert heat_pump.writes == [("coil", 0, 0, 1)]
    assert heat_pump.registers["coil"][0] == 0
    assert len(heat_pump.clients) == 1
    assert heat_pump.clients[0].closed


async def test_queued_switch_calls_stop_when_write_access_is_switched_off(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Calls that were waiting do not write after write access was revoked."""
    await _set_options(hass, loaded_entry, SWITCHES)
    switch = entity_id(hass, loaded_entry, "switch", "heating_cooling_enabled")
    heat_pump.gate = asyncio.Event()
    calls = [
        hass.async_create_task(
            hass.services.async_call(
                "switch", "toggle", {"entity_id": switch}, blocking=True
            )
        )
        for _ in range(6)
    ]
    await _wait_until_on_the_bus(heat_pump)

    # the administrator switches write access off while calls are waiting
    hass.config_entries.async_update_entry(
        loaded_entry, options={CONF_SCAN_INTERVAL: 30}
    )
    reload = hass.async_create_task(
        hass.config_entries.async_reload(loaded_entry.entry_id)
    )
    await _let_tasks_run()
    heat_pump.gate.set()
    await reload
    await asyncio.gather(*calls, return_exceptions=True)
    await hass.async_block_till_done()

    # only the write that was already on the bus was sent
    assert heat_pump.writes == [("coil", 0, 0, 1)]
    assert loaded_entry.runtime_data.client.writable == frozenset()
    # one connection is open: the one of the reloaded entry
    assert [client.closed for client in heat_pump.clients].count(False) == 1
    assert not heat_pump.clients[-1].closed
