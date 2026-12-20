"""Modbus access to the heat pump.

This module is the only place that talks to pymodbus. Reading is always
possible. Writing is refused for every address that was not handed to the
client as writable when it was created; without such addresses the client
never sends a write request. Every write is verified by reading the value
back.

Error texts never name the gateway address or the serial port: they reach
the user who called a service. The endpoint is only written to the debug
log.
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
    VERIFY_DELAYS,
)
from .profiles import RegisterType

_LOGGER = logging.getLogger(__name__)

type PymodbusClient = AsyncModbusTcpClient | AsyncModbusSerialClient

# Modbus exception codes that mean "this address or function does not exist".
# Everything else (busy, gateway errors, ...) is a temporary problem.
EXCEPTION_ILLEGAL_FUNCTION = 1
EXCEPTION_ILLEGAL_ADDRESS = 2
EXCEPTION_ILLEGAL_VALUE = 3
_UNSUPPORTED_CODES = frozenset(
    {EXCEPTION_ILLEGAL_FUNCTION, EXCEPTION_ILLEGAL_ADDRESS, EXCEPTION_ILLEGAL_VALUE}
)

type WritableAddresses = frozenset[tuple[RegisterType, int]]

_WRITABLE_TYPES = frozenset({RegisterType.COIL, RegisterType.HOLDING})


class ThermaVError(Exception):
    """Base class for all errors of the client."""


class ThermaVConnectionError(ThermaVError):
    """The gateway or the heat pump cannot be reached or does not answer."""


class ThermaVNoResponseError(ThermaVConnectionError):
    """The connection is open, but the heat pump does not answer."""


class ThermaVClosedError(ThermaVConnectionError):
    """The client was closed and does not send anything any more."""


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


class ThermaVWriteNotAllowedError(ThermaVError):
    """A write was requested although write access is not allowed."""


class ThermaVVerifyError(ThermaVError):
    """The value read back after a write differs from the value written."""

    def __init__(
        self, register_type: RegisterType, address: int, expected: int, actual: int
    ) -> None:
        """Initialize the error."""
        super().__init__(
            f"Wrote {expected} to {register_type.value} {address}, "
            f"but read back {actual}"
        )
        self.register_type = register_type
        self.address = address
        self.expected = expected
        self.actual = actual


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
        """Return a short description of the endpoint for the debug log."""
        if self.connection_type == CONNECTION_SERIAL:
            return str(self.serial_port)
        return f"{self.host}:{self.port}"


def _build_pymodbus_client(settings: ConnectionSettings) -> PymodbusClient:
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
    """Serialized Modbus client.

    All requests go through one lock, so there is never more than one request
    on the bus, no matter whether it comes from the coordinator, from an
    entity or from the ``read_register`` service.
    """

    def __init__(
        self,
        settings: ConnectionSettings,
        *,
        writable: WritableAddresses = frozenset(),
    ) -> None:
        """Initialize the client. No connection is opened yet.

        ``writable`` lists the coils and holding registers that may be
        written. The default is empty: a read-only client.
        """
        if any(register_type not in _WRITABLE_TYPES for register_type, _ in writable):
            raise ValueError("Only coils and holding registers can be written")
        self._settings = settings
        self._writable = writable
        self._client: PymodbusClient | None = None
        self._lock = asyncio.Lock()
        self._last_request_end = 0.0
        self._closed = False

    @property
    def settings(self) -> ConnectionSettings:
        """Return the connection settings."""
        return self._settings

    @property
    def writable(self) -> WritableAddresses:
        """Return the addresses this client may write."""
        return self._writable

    @property
    def connected(self) -> bool:
        """Return True while the transport is connected."""
        return self._client is not None and self._client.connected

    async def async_close(self) -> None:
        """Close the connection for good.

        A closed client never connects again: requests that were still
        waiting for the lock fail instead of being sent. This matters when
        the config entry is reloaded with less write access; the new entry
        gets a new client.
        """
        self._closed = True
        async with self._lock:
            self._close()

    def _close(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                client.close()
            except Exception:
                _LOGGER.debug("Error while closing the connection", exc_info=True)

    async def _ensure_connected(self) -> PymodbusClient:
        if self._closed:
            raise ThermaVClosedError("The connection was closed")
        if self._client is not None and self._client.connected:
            return self._client
        self._close()
        client = _build_pymodbus_client(self._settings)
        try:
            connected = await client.connect()
        except (ModbusException, OSError, TimeoutError) as err:
            client.close()
            _LOGGER.debug("Cannot connect to %s: %s", self._settings.target, err)
            raise ThermaVConnectionError("Cannot connect to the gateway") from err
        if not connected:
            client.close()
            _LOGGER.debug("Cannot connect to %s", self._settings.target)
            raise ThermaVConnectionError("Cannot connect to the gateway")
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
            return await self._read(client, register_type, address, count)

    async def async_write(
        self, register_type: RegisterType, address: int, value: int
    ) -> None:
        """Write one coil or one holding register and verify it.

        ``value`` is 0/1 for a coil and the unsigned 16 bit value for a
        register. After the write the address is read back. The whole
        sequence holds the lock, so no other request gets in between.

        Raises ThermaVWriteNotAllowedError without sending anything if the
        address is not writable, ThermaVRegisterError if the heat pump rejects
        the write, ThermaVVerifyError if the value read back differs and
        ThermaVConnectionError if there is no answer.
        """
        if (register_type, address) not in self._writable:
            raise ThermaVWriteNotAllowedError(
                f"Writing {register_type.value} {address} is not allowed"
            )
        if register_type is RegisterType.COIL:
            if value not in (0, 1):
                raise ValueError(f"Invalid coil value: {value}")
        elif not 0 <= value <= 0xFFFF:
            raise ValueError(f"Invalid register value: {value}")

        async with self._lock:
            client = await self._ensure_connected()
            await self._pause_between_requests()
            device_id = self._settings.slave_id
            try:
                if register_type is RegisterType.COIL:
                    result = await client.write_coil(
                        address, bool(value), device_id=device_id
                    )
                else:
                    result = await client.write_register(
                        address, value, device_id=device_id
                    )
            except (ModbusException, OSError, TimeoutError) as err:
                self._close()
                _LOGGER.debug(
                    "No answer from %s (write %s %s): %s",
                    self._settings.target,
                    register_type.value,
                    address,
                    err,
                )
                raise ThermaVNoResponseError(
                    f"No answer (write {register_type.value} {address})"
                ) from err
            finally:
                self._last_request_end = asyncio.get_running_loop().time()

            if result.isError():
                code = int(getattr(result, "exception_code", 0))
                raise ThermaVRegisterError(register_type, address, 1, code)

            actual = value
            for delay in VERIFY_DELAYS:
                await asyncio.sleep(delay)
                actual = (await self._read(client, register_type, address, 1))[0]
                if actual == value:
                    return
            raise ThermaVVerifyError(register_type, address, value, actual)

    async def _read(
        self,
        client: PymodbusClient,
        register_type: RegisterType,
        address: int,
        count: int,
    ) -> list[int]:
        """Send one read request. The caller holds the lock."""
        await self._pause_between_requests()
        try:
            result = await self._send_read(client, register_type, address, count)
        except (ModbusException, OSError, TimeoutError) as err:
            # No answer: drop the connection so the next cycle starts clean.
            self._close()
            _LOGGER.debug(
                "No answer from %s (%s %s): %s",
                self._settings.target,
                register_type.value,
                address,
                err,
            )
            raise ThermaVNoResponseError(
                f"No answer ({register_type.value} {address})"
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
                f"Incomplete answer ({register_type.value} {address}): "
                f"{len(values)} of {count} values"
            )
        return values

    async def _pause_between_requests(self) -> None:
        """Keep a short silence on the bus between two requests."""
        elapsed = asyncio.get_running_loop().time() - self._last_request_end
        if self._last_request_end and elapsed < REQUEST_PAUSE:
            await asyncio.sleep(REQUEST_PAUSE - elapsed)

    async def _send_read(
        self,
        client: PymodbusClient,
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
