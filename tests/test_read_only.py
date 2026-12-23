"""Tests that nothing is written to the heat pump without write access."""

from __future__ import annotations

from pathlib import Path
import re

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lg_therma_v.client import (
    ConnectionSettings,
    ThermaVClient,
    ThermaVWriteNotAllowedError,
)
from custom_components.lg_therma_v.const import (
    CONF_ALLOW_WRITE,
    CONF_CLIMATE,
    CONF_EXPERIMENTAL_SETPOINTS,
    CONNECTION_TCP,
)
from custom_components.lg_therma_v.coordinator import WriteSettings
from custom_components.lg_therma_v.diagnostics import async_get_config_entry_diagnostics
from custom_components.lg_therma_v.profiles import PROFILES, RegisterType

from .common import advance
from .conftest import HOST, FakeHeatPump

SETTINGS = ConnectionSettings(
    connection_type=CONNECTION_TCP, slave_id=1, host=HOST, port=502
)

SOURCE = Path(__file__).parent.parent / "custom_components" / "lg_therma_v"


async def test_no_write_request_is_ever_sent(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Setup, polling, service, diagnostics, reload and unload only read."""
    for _ in range(5):
        await advance(hass, freezer, 30)
    for register_type in ("coil", "discrete", "holding", "input"):
        await hass.services.async_call(
            "lg_therma_v",
            "read_register",
            {"register_type": register_type, "address": 0, "count": 3},
            blocking=True,
            return_response=True,
        )
    await async_get_config_entry_diagnostics(hass, loaded_entry)
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(loaded_entry.entry_id)
    await hass.async_block_till_done()

    assert heat_pump.reads
    assert heat_pump.writes == []


async def test_only_read_only_entities(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Without write access there are no switch, number, select or climate entities."""
    registry = er.async_get(hass)
    domains = {
        entry.domain
        for entry in er.async_entries_for_config_entry(registry, loaded_entry.entry_id)
    }
    assert domains == {"binary_sensor", "sensor"}
    assert hass.services.async_services_for_domain("lg_therma_v").keys() == {
        "read_register"
    }
    assert loaded_entry.runtime_data.client.writable == frozenset()


async def test_client_refuses_to_write_without_permission(
    heat_pump: FakeHeatPump,
) -> None:
    """A client without writable addresses sends nothing, whatever is asked."""
    client = ThermaVClient(SETTINGS)
    for register_type, address, value in (
        (RegisterType.COIL, 0, 1),
        (RegisterType.HOLDING, 2, 400),
        (RegisterType.INPUT, 3, 1),
        (RegisterType.DISCRETE, 1, 1),
    ):
        with pytest.raises(ThermaVWriteNotAllowedError):
            await client.async_write(register_type, address, value)
    assert heat_pump.writes == []
    assert heat_pump.reads == []
    # no connection was opened either
    assert heat_pump.clients == []


async def test_client_only_writes_listed_addresses(heat_pump: FakeHeatPump) -> None:
    """Write access to the coils does not include any holding register."""
    client = ThermaVClient(SETTINGS, writable=frozenset({(RegisterType.COIL, 0)}))
    await client.async_write(RegisterType.COIL, 0, 0)
    for register_type, address in (
        (RegisterType.COIL, 1),
        (RegisterType.COIL, 3),
        (RegisterType.HOLDING, 0),
    ):
        with pytest.raises(ThermaVWriteNotAllowedError):
            await client.async_write(register_type, address, 1)
    assert heat_pump.writes == [("coil", 0, 0, 1)]
    await client.async_close()


def test_read_only_tables_can_never_be_writable() -> None:
    """Input registers and discrete inputs are rejected as writable addresses."""
    for register_type in (RegisterType.INPUT, RegisterType.DISCRETE):
        with pytest.raises(ValueError, match="Only coils and holding"):
            ThermaVClient(SETTINGS, writable=frozenset({(register_type, 0)}))


@pytest.mark.parametrize(
    "options",
    [
        {},
        {
            CONF_ALLOW_WRITE: False,
            CONF_EXPERIMENTAL_SETPOINTS: True,
            CONF_CLIMATE: True,
        },
    ],
)
def test_no_writable_address_without_write_access(options: dict) -> None:
    """Set points and climate do not count if write access itself is off."""
    settings = WriteSettings.from_options(options)
    assert settings.allow_write is False
    assert settings.setpoints is False
    assert settings.climate is False
    assert settings.writable_addresses(PROFILES["therma_v_r32_2021"]) == frozenset()


def test_write_access_alone_covers_only_the_coils() -> None:
    """Holding registers need the experimental set points in addition."""
    profile = PROFILES["therma_v_r32_2021"]
    coils = {(RegisterType.COIL, 0), (RegisterType.COIL, 1), (RegisterType.COIL, 2)}
    settings = WriteSettings.from_options({CONF_ALLOW_WRITE: True, CONF_CLIMATE: True})
    assert settings.writable_addresses(profile) == coils
    assert settings.climate is False

    settings = WriteSettings.from_options(
        {CONF_ALLOW_WRITE: True, CONF_EXPERIMENTAL_SETPOINTS: True}
    )
    assert settings.writable_addresses(profile) == coils | {
        (RegisterType.HOLDING, 0),
        (RegisterType.HOLDING, 2),
        (RegisterType.HOLDING, 4),
        (RegisterType.HOLDING, 8),
        (RegisterType.HOLDING, 9),
    }


def test_only_the_client_calls_modbus_write_functions() -> None:
    """Only client.py writes, and only single coils and single registers."""
    single = re.compile(r"\.write_coil\(|\.write_register\(")
    forbidden = re.compile(
        r"write_coils|write_registers|mask_write|readwrite_registers|"
        r"WriteSingle|WriteMultiple",
    )
    files = sorted(SOURCE.rglob("*.py"))
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not forbidden.search(text), path
        if path.name != "client.py":
            assert not single.search(text), path
