"""Tests that this version never writes to the heat pump."""

from __future__ import annotations

from pathlib import Path
import re

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lg_therma_v import PLATFORMS
from custom_components.lg_therma_v.client import ThermaVClient
from custom_components.lg_therma_v.diagnostics import async_get_config_entry_diagnostics

from .common import advance
from .conftest import FakeHeatPump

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


async def test_only_read_only_platforms(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """There are no switch, number, select or climate entities."""
    assert set(PLATFORMS) == {Platform.BINARY_SENSOR, Platform.SENSOR}
    registry = er.async_get(hass)
    domains = {
        entry.domain
        for entry in er.async_entries_for_config_entry(registry, loaded_entry.entry_id)
    }
    assert domains == {"binary_sensor", "sensor"}
    assert hass.services.async_services_for_domain("lg_therma_v").keys() == {
        "read_register"
    }


def test_client_has_no_write_function() -> None:
    """The Modbus client offers nothing that could write."""
    public = [name for name in dir(ThermaVClient) if not name.startswith("__")]
    assert not [name for name in public if "write" in name.lower()]


def test_source_contains_no_modbus_write_call() -> None:
    """No file of the integration calls a writing pymodbus function."""
    pattern = re.compile(
        r"write_coils?|write_registers?|mask_write|readwrite_registers|"
        r"WriteSingle|WriteMultiple",
    )
    files = sorted(SOURCE.rglob("*.py"))
    assert files
    for path in files:
        assert not pattern.search(path.read_text(encoding="utf-8")), path
