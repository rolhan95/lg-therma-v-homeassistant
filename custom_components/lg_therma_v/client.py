"""Read-only Modbus access to the heat pump.

This module is the only place that talks to pymodbus. It deliberately offers
read functions only: this version of the integration never sends a write
request to the heat pump.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from typing import Any

from pymodbus.client import AsyncModbusSerialClient, AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException
from pymodbus.framer import FramerType

from .const import (
    CONNECTION_RTU_OVER_TCP,
    CONNECTION_SERIAL,
    CONNECTION_TCP,
    REQUEST_PAUSE,
    REQUEST_RETRIES,
    REQUEST_TIMEOUT,
)
from .profiles import RegisterType

_LOGGER = logging.getLogger(__name__)

# Modbus exception codes that mean "this address or function does not exist".
# Everything else (busy, gateway errors, ...) is a temporary problem.
EXCEPTION_ILLEGAL_FUNCTION = 1
EXCEPTION_ILLEGAL_ADDRESS = 2
EXCEPTION_ILLEGAL_VALUE = 3
_UNSUPPORTED_CODES = frozenset(
    {EXCEPTION_ILLEGAL_FUNCTION, EXCEPTION_ILLEGAL_ADDRESS, EXCEPTION_ILLEGAL_VALUE}
)


class ThermaVError(Exception):
    """Base class for all errors of the client."""


class ThermaVConnectionError(ThermaVError):
    """The gateway or the heat pump cannot be reached or does not answer."""


class ThermaVNoResponseError(ThermaVConnectionError):
    """The connection is open, but the heat pump does not answer."""


class ThermaVRegisterError(ThermaVError):
    """The heat pump answered with a Modbus exception."""

    def __init__(
        self, register_type: RegisterType, address: int, count: int, code: int
    ) -> None:
        """Initialize the error."""
        super().__init__(
            f"Modbus exception {code} for {register_type.value} {address} (count {count})"
        )
        self.register_type = register_type
        self.address = address
        self.count = count
        self.code = code

    @property
    def unsupported(self) -> bool:
        """Return True if the device does not know the address or function."""
        return self.code in _UNSUPPORTED_CODES


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionSettings:
    """How the heat pump is reached."""

    connection_type: str
    slave_id: int
    host: str | None = None
    port: int | None = None
    serial_port: str | None = None
    baudrate: int | None = None

    @property
    def target(self) -> str:
        """Return a short description of the endpoint for log messages."""
        if self.connection_type == CONNECTION_SERIAL:
            return str(self.serial_port)
        return f"{self.host}:{self.port}"


def _build_pymodbus_client(
    settings: ConnectionSettings,
) -> AsyncModbusTcpClient | AsyncModbusSerialClient:
    """Create the pymodbus client for the configured connection type.

    Automatic reconnecting of pymodbus is switched off (``reconnect_delay=0``);
    the coordinator decides when the next attempt is made.
    """
    if settings.connection_type == CONNECTION_SERIAL:
        assert settings.serial_port is not None
        assert settings.baudrate is not None
        return AsyncModbusSerialClient(
            settings.serial_port,
            framer=FramerType.RTU,
            baudrate=settings.baudrate,
            bytesize=8,
            parity="N",
            stopbits=1,
            timeout=REQUEST_TIMEOUT,
            retries=REQUEST_RETRIES,
            reconnect_delay=0,
        )
    if settings.connection_type not in (CONNECTION_TCP, CONNECTION_RTU_OVER_TCP):
        raise ValueError(f"Unknown connection type: {settings.connection_type}")
    assert settings.host is not None
    assert settings.port is not None
    return AsyncModbusTcpClient(
        settings.host,
        port=settings.port,
        framer=(
            FramerType.RTU
            if settings.connection_type == CONNECTION_RTU_OVER_TCP
            else FramerType.SOCKET
        ),
        timeout=REQUEST_TIMEOUT,
        retries=REQUEST_RETRIES,
        reconnect_delay=0,
    )


class ThermaVClient:
    """Serialized, read-only Modbus client.

    All requests go through one lock, so there is never more than one request
    on the bus, no matter whether it comes from the coordinator or from the
    ``read_register`` service.
    """

    def __init__(self, settings: ConnectionSettings) -> None:
        """Initialize the client. No connection is opened yet."""
        self._settings = settings
        self._client: AsyncModbusTcpClient | AsyncModbusSerialClient | None = None
        self._lock = asyncio.Lock()
        self._last_request_end = 0.0

    @property
    def settings(self) -> ConnectionSettings:
        """Return the connection settings."""
        return self._settings

    @property
    def connected(self) -> bool:
        """Return True while the transport is connected."""
        return self._client is not None and self._client.connected

    async def async_close(self) -> None:
        """Close the connection."""
        async with self._lock:
            self._close()

    def _close(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                client.close()
            except Exception:
                _LOGGER.debug("Error while closing the connection", exc_info=True)

    async def _ensure_connected(
        self,
    ) -> AsyncModbusTcpClient | AsyncModbusSerialClient:
        if self._client is not None and self._client.connected:
            return self._client
        self._close()
        client = _build_pymodbus_client(self._settings)
        try:
            connected = await client.connect()
        except (ModbusException, OSError, TimeoutError) as err:
            client.close()
            raise ThermaVConnectionError(
                f"Cannot connect to {self._settings.target}: {err}"
            ) from err
        if not connected:
            client.close()
            raise ThermaVConnectionError(f"Cannot connect to {self._settings.target}")
        self._client = client
        return client

    async def async_read(
        self, register_type: RegisterType, address: int, count: int = 1
    ) -> list[int]:
        """Read ``count`` values starting at ``address``.

        Coils and discrete inputs are returned as 0/1, registers as unsigned
        16 bit values.

        Raises ThermaVConnectionError if there is no (valid) answer and
        ThermaVRegisterError if the heat pump answers with a Modbus exception.
        """
        async with self._lock:
            client = await self._ensure_connected()
            await self._pause_between_requests()
            try:
                result = await self._send(client, register_type, address, count)
            except (ModbusException, OSError, TimeoutError) as err:
                # No answer: drop the connection so the next cycle starts clean.
                self._close()
                raise ThermaVNoResponseError(
                    f"No answer from {self._settings.target} "
                    f"({register_type.value} {address}): {err}"
                ) from err
            finally:
                self._last_request_end = asyncio.get_running_loop().time()

            if result.isError():
                code = int(getattr(result, "exception_code", 0))
                raise ThermaVRegisterError(register_type, address, count, code)

            if register_type in (RegisterType.COIL, RegisterType.DISCRETE):
                values = [int(bool(bit)) for bit in result.bits[:count]]
            else:
                values = [int(value) & 0xFFFF for value in result.registers[:count]]
            if len(values) != count:
                self._close()
                raise ThermaVNoResponseError(
                    f"Incomplete answer from {self._settings.target} "
                    f"({register_type.value} {address}): "
                    f"{len(values)} of {count} values"
                )
            return values

    async def _pause_between_requests(self) -> None:
        """Keep a short silence on the bus between two requests."""
        elapsed = asyncio.get_running_loop().time() - self._last_request_end
        if self._last_request_end and elapsed < REQUEST_PAUSE:
            await asyncio.sleep(REQUEST_PAUSE - elapsed)

    async def _send(
        self,
        client: AsyncModbusTcpClient | AsyncModbusSerialClient,
        register_type: RegisterType,
        address: int,
        count: int,
    ) -> Any:
        device_id = self._settings.slave_id
        if register_type is RegisterType.COIL:
            return await client.read_coils(address, count=count, device_id=device_id)
        if register_type is RegisterType.DISCRETE:
            return await client.read_discrete_inputs(
                address, count=count, device_id=device_id
            )
        if register_type is RegisterType.INPUT:
            return await client.read_input_registers(
                address, count=count, device_id=device_id
            )
        return await client.read_holding_registers(
            address, count=count, device_id=device_id
        )
