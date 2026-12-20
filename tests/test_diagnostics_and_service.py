"""Tests for the diagnostics dump and the read_register service."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import pytest
from pytest_homeassistant.common import MockConfigEntry
import voluptuous as vol

from custom_components.lg_therma_v.diagnostics import async_get_config_entry_diagnostics

from .conftest import HOST, FakeHeatPump


async def _read(hass: HomeAssistant, **data):
    return await hass.services.async_call(
        "lg_therma_v", "read_register", data, blocking=True, return_response=True
    )


async def test_diagnostics_raw_dump(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The dump lists every register that was read, raw and decoded."""
    heat_pump.registers["input"][20] = 4321  # a register without an entity
    await loaded_entry.runtime_data.async_refresh()
    result = await async_get_config_entry_diagnostics(hass, loaded_entry)

    assert result["entry"]["data"]["host"] == "**REDACTED**"
    assert HOST not in str(result)
    assert result["profile"]["id"] == "therma_v_r32_2021"
    assert result["poll"]["blocks"] == [
        {"type": "coil", "start": 0, "count": 3},
        {"type": "discrete", "start": 0, "count": 14},
        {"type": "input", "start": 0, "count": 14},
        {"type": "input", "start": 16, "count": 9},
        {"type": "holding", "start": 0, "count": 10},
    ]
    assert result["poll"]["unsupported"] == {}
    assert result["write"] == {
        "writable": [],
        "setpoint_interval_minutes": 15,
        "setpoint_min_change": 1.0,
    }

    registers = result["registers"]
    assert [row["address"] for row in registers["coil"]] == [0, 1, 2]
    assert len(registers["discrete"]) == 14
    assert len(registers["input"]) == 23
    assert len(registers["holding"]) == 10

    inputs = {row["address"]: row for row in registers["input"]}
    assert inputs[12] == {
        "address": 12,
        "raw": 65486,
        "raw_signed": -50,
        "raw_hex": "0xFFCE",
        "key": "outdoor_temperature",
        "value": -5.0,
    }
    # registers without an entity are part of the dump as raw values
    assert inputs[20] == {
        "address": 20,
        "raw": 4321,
        "raw_signed": 4321,
        "raw_hex": "0x10E1",
    }
    coils = {row["address"]: row for row in registers["coil"]}
    assert coils[0] == {
        "address": 0,
        "raw": 1,
        "key": "heating_cooling_enabled",
        "value": True,
    }
    assert result["calculated"]["thermal_power_kw"] == pytest.approx(7.1162, abs=1e-4)


async def test_diagnostics_lists_unsupported_registers(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """Addresses the device rejected are named in the dump."""
    heat_pump.illegal.update({("holding", 9), ("input", 24)})
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await async_get_config_entry_diagnostics(hass, config_entry)
    assert result["poll"]["unsupported"] == {"holding": [9], "input": [24]}


async def test_read_register_service(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """The service returns raw values and, for registers, signed values."""
    heat_pump.reads.clear()
    assert await _read(hass, register_type="input", address=3) == {
        "register_type": "input",
        "address": 3,
        "count": 1,
        "values": [352],
        "values_signed": [352],
    }
    assert heat_pump.reads == [("input", 3, 1, 1)]

    result = await _read(hass, register_type="input", address=12, count=2)
    assert result["values"] == [65486, 15]
    assert result["values_signed"] == [-50, 15]

    result = await _read(
        hass,
        register_type="coil",
        address=0,
        count=3,
        config_entry_id=loaded_entry.entry_id,
    )
    assert result["values"] == [1, 1, 0]
    assert "values_signed" not in result

    # addresses outside the profile can be probed, e.g. the energy counters
    heat_pump.registers["input"][36] = 777
    result = await _read(hass, register_type="input", address=36, count=10)
    assert result["values"][0] == 777
    assert len(result["values"]) == 10


async def test_read_register_service_errors(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Errors of the heat pump and wrong input are reported."""
    heat_pump.illegal.add(("holding", 100))
    with pytest.raises(HomeAssistantError, match="Modbus exception 2"):
        await _read(hass, register_type="holding", address=100)

    with pytest.raises(ServiceValidationError):
        await _read(hass, register_type="input", address=3, config_entry_id="nope")

    with pytest.raises(vol.Invalid):
        await _read(hass, register_type="input", address=3, count=33)

    with pytest.raises(vol.Invalid):
        await _read(hass, register_type="register", address=3)


async def test_read_register_service_without_loaded_entry(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Without a loaded heat pump the service explains what is missing."""
    await hass.config_entries.async_unload(loaded_entry.entry_id)
    await hass.async_block_till_done()
    heat_pump.reads.clear()
    with pytest.raises(ServiceValidationError):
        await _read(hass, register_type="input", address=3)
    assert heat_pump.reads == []
