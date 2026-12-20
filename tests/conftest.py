"""Shared fixtures: a fake heat pump behind a mocked pymodbus client."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
import sys
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from pymodbus.exceptions import ModbusIOException
import pytest

if sys.platform == "win32":  # pragma: no cover - local development on Windows only
    # On Windows the asyncio event loop needs real sockets (socketpair). The
    # tests never open a network connection: pymodbus is replaced by a fake.
    # In CI (Linux) the socket block of the Home Assistant test plugin stays on.
    import pytest_socket

    pytest_socket.disable_socket = lambda *args, **kwargs: None

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lg_therma_v.const import (
    CONF_CONNECTION_TYPE,
    CONF_PROFILE,
    CONF_SCAN_INTERVAL,
    CONF_SLAVE_ID,
    CONNECTION_TCP,
    DOMAIN,
)

HOST = "192.0.2.10"

# Realistic values of a heat pump that is heating at -5.0 °C outdoor temperature.
DEFAULT_REGISTERS: dict[str, dict[int, int]] = {
    "coil": {0: 1, 1: 1, 2: 0},
    "discrete": {1: 1, 3: 1, 4: 0, 13: 0},
    "input": {
        0: 0,  # error code
        1: 2,  # heating
        2: 301,  # inlet 30.1 °C
        3: 352,  # outlet 35.2 °C
        5: 480,  # DHW tank 48.0 °C
        7: 215,  # room 21.5 °C
        8: 200,  # flow 20.0 l/min
        12: 65486,  # outdoor -5.0 °C (two's complement)
        13: 15,  # 1.5 bar
        24: 45,  # 45 Hz
    },
    "holding": {
        0: 4,  # heat
        1: 0,  # water outlet control
        2: 350,  # 35.0 °C
        4: 65534,  # -2 K
        8: 480,  # 48.0 °C
        9: 0,
    },
}


class FakeHeatPump:
    """State of the simulated heat pump, shared by all fake clients."""

    def __init__(self) -> None:
        """Initialize with realistic default values."""
        self.registers = {
            table: dict(values) for table, values in DEFAULT_REGISTERS.items()
        }
        # (table, address) pairs the device answers with "illegal data address"
        self.illegal: set[tuple[str, int]] = set()
        # exception code returned for every request, if set
        self.exception_code: int | None = None
        self.connect_ok = True
        # raised by connect(), like pymodbus or the operating system would
        self.connect_error: Exception | None = None
        self.respond = True
        # the device rejects requests for more than this many values
        self.max_count: int | None = None
        # while set and not released, every request waits here
        self.gate: asyncio.Event | None = None
        # writes: exception code per (table, address) the device rejects with
        self.write_reject: dict[tuple[str, int], int] = {}
        # (table, address) pairs the device acknowledges without changing them
        self.write_ignored: set[tuple[str, int]] = set()
        # the device answers "no response" to writes only
        self.write_respond = True
        # number of reads that still return the old value after a write
        self.write_lag = 0
        self._pending: dict[tuple[str, int], list[int]] = {}
        # log of everything that was sent
        self.reads: list[tuple[str, int, int, int]] = []
        self.writes: list[tuple[Any, ...]] = []
        self.clients: list[FakeModbusClient] = []
        self.in_flight = 0
        self.max_in_flight = 0

    def read(self, table: str, address: int, count: int, device_id: int) -> Any:
        """Answer a read request like pymodbus would."""
        self.reads.append((table, address, count, device_id))
        if not self.respond:
            raise ModbusIOException("No response received after 1 retries")
        if self.exception_code is not None:
            return SimpleNamespace(
                isError=lambda: True, exception_code=self.exception_code
            )
        if self.max_count is not None and count > self.max_count:
            return SimpleNamespace(isError=lambda: True, exception_code=2)
        if any((table, a) in self.illegal for a in range(address, address + count)):
            return SimpleNamespace(isError=lambda: True, exception_code=2)
        for a in range(address, address + count):
            if (pending := self._pending.get((table, a))) is not None:
                if pending[1] <= 0:
                    self.registers[table][a] = pending[0]
                    del self._pending[table, a]
                else:
                    pending[1] -= 1
        values = [
            self.registers[table].get(a, 0) for a in range(address, address + count)
        ]
        if table in ("coil", "discrete"):
            # pymodbus pads bit answers to full bytes
            bits = [bool(v) for v in values] + [False] * (-count % 8)
            return SimpleNamespace(isError=lambda: False, bits=bits)
        return SimpleNamespace(isError=lambda: False, registers=values)

    def write(self, table: str, address: int, value: int, device_id: int) -> Any:
        """Answer a write request like pymodbus would."""
        self.writes.append((table, address, value, device_id))
        if not self.respond or not self.write_respond:
            raise ModbusIOException("No response received after 1 retries")
        if self.exception_code is not None:
            return SimpleNamespace(
                isError=lambda: True, exception_code=self.exception_code
            )
        if (code := self.write_reject.get((table, address))) is not None:
            return SimpleNamespace(isError=lambda: True, exception_code=code)
        if (table, address) not in self.write_ignored:
            if self.write_lag:
                self._pending[table, address] = [int(value), self.write_lag]
            else:
                self.registers[table][address] = int(value)
        return SimpleNamespace(isError=lambda: False)


class FakeModbusClient:
    """Stands in for AsyncModbusTcpClient and AsyncModbusSerialClient."""

    def __init__(self, device: FakeHeatPump, kind: str, args: Any, kwargs: Any) -> None:
        """Remember how the client was created."""
        self.device = device
        self.kind = kind
        self.args = args
        self.kwargs = kwargs
        self.connected = False
        self.closed = False
        device.clients.append(self)

    async def connect(self) -> bool:
        """Open the fake connection."""
        if self.device.connect_error is not None:
            raise self.device.connect_error
        self.connected = self.device.connect_ok
        return self.connected

    def close(self) -> None:
        """Close the fake connection."""
        self.connected = False
        self.closed = True

    async def _read(self, table: str, address: int, count: int, device_id: int) -> Any:
        device = self.device
        device.in_flight += 1
        device.max_in_flight = max(device.max_in_flight, device.in_flight)
        try:
            if device.gate is not None:
                await device.gate.wait()
            return device.read(table, address, count, device_id)
        finally:
            device.in_flight -= 1

    async def read_coils(self, address: int, *, count: int = 1, device_id: int = 1):
        """Read coils."""
        return await self._read("coil", address, count, device_id)

    async def read_discrete_inputs(
        self, address: int, *, count: int = 1, device_id: int = 1
    ):
        """Read discrete inputs."""
        return await self._read("discrete", address, count, device_id)

    async def read_input_registers(
        self, address: int, *, count: int = 1, device_id: int = 1
    ):
        """Read input registers."""
        return await self._read("input", address, count, device_id)

    async def read_holding_registers(
        self, address: int, *, count: int = 1, device_id: int = 1
    ):
        """Read holding registers."""
        return await self._read("holding", address, count, device_id)

    async def _write(self, table: str, address: int, value: int, device_id: int) -> Any:
        device = self.device
        device.in_flight += 1
        device.max_in_flight = max(device.max_in_flight, device.in_flight)
        try:
            if device.gate is not None:
                await device.gate.wait()
            return device.write(table, address, value, device_id)
        finally:
            device.in_flight -= 1

    async def write_coil(
        self,
        address: int,
        value: bool,
        *,
        device_id: int = 1,
        no_response_expected: bool = False,
    ):
        """Write one coil."""
        return await self._write("coil", address, int(value), device_id)

    async def write_register(
        self,
        address: int,
        value: int,
        *,
        device_id: int = 1,
        no_response_expected: bool = False,
    ):
        """Write one holding register."""
        return await self._write("holding", address, value, device_id)

    # The integration must never call these. They only record a violation.
    async def write_coils(self, *args: Any, **kwargs: Any) -> None:
        """Record a forbidden write."""
        self.device.writes.append(("write_coils", args, kwargs))

    async def write_registers(self, *args: Any, **kwargs: Any) -> None:
        """Record a forbidden write."""
        self.device.writes.append(("write_registers", args, kwargs))


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow custom integrations in all tests."""
    return


@pytest.fixture(autouse=True)
def no_request_pause() -> Generator[None]:
    """Do not wait between two requests or before reading back in tests."""
    with (
        patch("custom_components.lg_therma_v.client.REQUEST_PAUSE", 0),
        patch("custom_components.lg_therma_v.client.VERIFY_DELAYS", (0, 0)),
    ):
        yield


@pytest.fixture
def heat_pump() -> Generator[FakeHeatPump]:
    """Replace pymodbus by a fake heat pump."""
    device = FakeHeatPump()

    def tcp(*args: Any, **kwargs: Any) -> FakeModbusClient:
        return FakeModbusClient(device, "tcp", args, kwargs)

    def serial(*args: Any, **kwargs: Any) -> FakeModbusClient:
        return FakeModbusClient(device, "serial", args, kwargs)

    with (
        patch("custom_components.lg_therma_v.client.AsyncModbusTcpClient", tcp),
        patch("custom_components.lg_therma_v.client.AsyncModbusSerialClient", serial),
    ):
        yield device


@pytest.fixture
def config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry for a heat pump behind a Modbus TCP gateway."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="LG Therma V",
        data={
            CONF_CONNECTION_TYPE: CONNECTION_TCP,
            CONF_SLAVE_ID: 1,
            CONF_PROFILE: "therma_v_r32_2021",
            CONF_HOST: HOST,
            CONF_PORT: 502,
        },
        options={CONF_SCAN_INTERVAL: 30},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """Set up the integration with the fake heat pump.

    Time is frozen before the setup, so the poll timer and the tests use the
    same clock.
    """
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
