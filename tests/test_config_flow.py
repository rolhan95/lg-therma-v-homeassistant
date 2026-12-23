"""Tests for the config flow, the reconfigure flow and the options flow."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pymodbus.framer import FramerType
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lg_therma_v.const import (
    CONF_ALLOW_WRITE,
    CONF_BAUDRATE,
    CONF_CLIMATE,
    CONF_CONNECTION_TYPE,
    CONF_EXPERIMENTAL_SETPOINTS,
    CONF_POWER_SENSOR,
    CONF_PROFILE,
    CONF_SCAN_INTERVAL,
    CONF_SERIAL_PORT,
    CONF_SETPOINT_INTERVAL,
    CONF_SETPOINT_MIN_CHANGE,
    CONF_SLAVE_ID,
    CONNECTION_RTU_OVER_TCP,
    CONNECTION_SERIAL,
    CONNECTION_TCP,
    DOMAIN,
)

from .conftest import HOST, FakeHeatPump

PROFILE = "therma_v_r32_2021"


@pytest.fixture
def no_setup():
    """Do not set up the entry that a flow creates."""
    with patch(
        "custom_components.lg_therma_v.async_setup_entry", return_value=True
    ) as mock:
        yield mock


async def _start(hass: HomeAssistant, connection_type: str, slave_id: int = 1):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_CONNECTION_TYPE: connection_type,
            CONF_SLAVE_ID: slave_id,
            CONF_PROFILE: PROFILE,
            CONF_SCAN_INTERVAL: 45,
        },
    )


async def test_user_flow_modbus_tcp(
    hass: HomeAssistant, heat_pump: FakeHeatPump, no_setup
) -> None:
    """Modbus TCP: the flow tests the connection by reading input register 3."""
    result = await _start(hass, CONNECTION_TCP)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "network"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: f" {HOST} ", CONF_PORT: 502}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "LG Therma V"
    assert result["data"] == {
        CONF_CONNECTION_TYPE: CONNECTION_TCP,
        CONF_SLAVE_ID: 1,
        CONF_PROFILE: PROFILE,
        CONF_HOST: HOST,
        CONF_PORT: 502,
    }
    # write access is off unless it was switched on
    assert result["options"] == {CONF_SCAN_INTERVAL: 45, CONF_ALLOW_WRITE: False}

    # exactly one request: input register 3 (water outlet temperature)
    assert heat_pump.reads == [("input", 3, 1, 1)]
    client = heat_pump.clients[0]
    assert client.kind == "tcp"
    assert client.args == (HOST,)
    assert client.kwargs["port"] == 502
    assert client.kwargs["framer"] is FramerType.SOCKET
    # pymodbus must not reconnect on its own
    assert client.kwargs["reconnect_delay"] == 0
    assert client.closed
    assert heat_pump.writes == []


async def test_user_flow_rtu_over_tcp(
    hass: HomeAssistant, heat_pump: FakeHeatPump, no_setup
) -> None:
    """RTU over TCP uses the RTU framer on a TCP connection."""
    result = await _start(hass, CONNECTION_RTU_OVER_TCP, slave_id=7)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 4196}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_CONNECTION_TYPE] == CONNECTION_RTU_OVER_TCP
    assert result["data"][CONF_PORT] == 4196

    client = heat_pump.clients[0]
    assert client.kind == "tcp"
    assert client.kwargs["framer"] is FramerType.RTU
    assert heat_pump.reads == [("input", 3, 1, 7)]


async def test_user_flow_serial(
    hass: HomeAssistant, heat_pump: FakeHeatPump, no_setup
) -> None:
    """Serial: 8N1 with the chosen baud rate."""
    result = await _start(hass, CONNECTION_SERIAL)
    assert result["step_id"] == "serial"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_SERIAL_PORT: "/dev/ttyUSB0", CONF_BAUDRATE: "9600"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_CONNECTION_TYPE: CONNECTION_SERIAL,
        CONF_SLAVE_ID: 1,
        CONF_PROFILE: PROFILE,
        CONF_SERIAL_PORT: "/dev/ttyUSB0",
        CONF_BAUDRATE: 9600,
    }
    client = heat_pump.clients[0]
    assert client.kind == "serial"
    assert client.args == ("/dev/ttyUSB0",)
    assert client.kwargs["baudrate"] == 9600
    assert client.kwargs["bytesize"] == 8
    assert client.kwargs["parity"] == "N"
    assert client.kwargs["stopbits"] == 1
    assert client.kwargs["framer"] is FramerType.RTU


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("connect", "cannot_connect"),
        ("silent", "no_response"),
        ("illegal", "invalid_response"),
        # Modbus TCP gateways answer with exception 11 if the RTU device is silent
        ("gateway", "no_response"),
    ],
)
async def test_user_flow_errors_and_recovery(
    hass: HomeAssistant, heat_pump: FakeHeatPump, no_setup, fault: str, error: str
) -> None:
    """Each kind of failure shows its own message; a retry then succeeds."""
    if fault == "connect":
        heat_pump.connect_ok = False
    elif fault == "silent":
        heat_pump.respond = False
    elif fault == "gateway":
        heat_pump.exception_code = 11
    else:
        heat_pump.illegal.add(("input", 3))

    result = await _start(hass, CONNECTION_TCP)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 502}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "network"
    assert result["errors"] == {"base": error}
    assert all(client.closed for client in heat_pump.clients)

    heat_pump.connect_ok = True
    heat_pump.respond = True
    heat_pump.illegal.clear()
    heat_pump.exception_code = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 502}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """The same gateway and slave ID cannot be set up twice."""
    result = await _start(hass, CONNECTION_TCP)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 502}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert heat_pump.reads == []


async def test_user_flow_other_slave_id_is_allowed(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    no_setup,
) -> None:
    """A second heat pump on the same gateway with another slave ID works."""
    result = await _start(hass, CONNECTION_TCP, slave_id=2)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 502}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reconfigure_flow(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Reconfigure changes the connection and keeps the options."""
    result = await loaded_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    # poll interval and write access live in the options, not in this flow
    assert CONF_SCAN_INTERVAL not in result["data_schema"].schema
    assert CONF_ALLOW_WRITE not in result["data_schema"].schema

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_CONNECTION_TYPE: CONNECTION_RTU_OVER_TCP,
            CONF_SLAVE_ID: 3,
            CONF_PROFILE: PROFILE,
        },
    )
    assert result["step_id"] == "network"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.0.2.20", CONF_PORT: 4196}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert loaded_entry.data == {
        CONF_CONNECTION_TYPE: CONNECTION_RTU_OVER_TCP,
        CONF_SLAVE_ID: 3,
        CONF_PROFILE: PROFILE,
        CONF_HOST: "192.0.2.20",
        CONF_PORT: 4196,
    }
    assert loaded_entry.options == {CONF_SCAN_INTERVAL: 30}
    # after the reload the new settings are in use
    assert heat_pump.clients[-1].args == ("192.0.2.20",)
    assert heat_pump.reads[-1][3] == 3


async def test_reconfigure_flow_same_endpoint_is_not_a_duplicate(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Saving the unchanged settings of the own entry works."""
    result = await loaded_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_CONNECTION_TYPE: CONNECTION_TCP,
            CONF_SLAVE_ID: 1,
            CONF_PROFILE: PROFILE,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 502}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"


async def test_options_flow(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Options: poll interval and power sensor; clearing the sensor removes it."""
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SCAN_INTERVAL: 60, CONF_POWER_SENSOR: "sensor.heat_pump_power"},
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry.options == {
        CONF_SCAN_INTERVAL: 60,
        CONF_POWER_SENSOR: "sensor.heat_pump_power",
        CONF_ALLOW_WRITE: False,
    }
    # the entry was reloaded with the new interval
    assert loaded_entry.runtime_data.update_interval.total_seconds() == 60

    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 20}
    )
    await hass.async_block_till_done()
    assert loaded_entry.options == {CONF_SCAN_INTERVAL: 20, CONF_ALLOW_WRITE: False}


async def test_user_flow_with_write_access(
    hass: HomeAssistant, heat_pump: FakeHeatPump
) -> None:
    """Write access can be switched on during setup; it is stored as an option."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_CONNECTION_TYPE: CONNECTION_TCP,
            CONF_SLAVE_ID: 1,
            CONF_PROFILE: PROFILE,
            CONF_SCAN_INTERVAL: 30,
            CONF_ALLOW_WRITE: True,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 502}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {CONF_SCAN_INTERVAL: 30, CONF_ALLOW_WRITE: True}
    # setting up never writes
    assert heat_pump.writes == []


async def test_options_flow_write_access_only(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """With write access the set points are asked; declining ends the flow."""
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 30, CONF_ALLOW_WRITE: True}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "write"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_EXPERIMENTAL_SETPOINTS: False}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry.options == {
        CONF_SCAN_INTERVAL: 30,
        CONF_ALLOW_WRITE: True,
        CONF_EXPERIMENTAL_SETPOINTS: False,
    }
    assert heat_pump.writes == []


async def test_options_flow_set_points(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """With the set points allowed, lock, minimum change and climate are asked."""
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 30, CONF_ALLOW_WRITE: True}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_EXPERIMENTAL_SETPOINTS: True}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "setpoints"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SETPOINT_INTERVAL: 30,
            CONF_SETPOINT_MIN_CHANGE: 2,
            CONF_CLIMATE: True,
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry.options == {
        CONF_SCAN_INTERVAL: 30,
        CONF_ALLOW_WRITE: True,
        CONF_EXPERIMENTAL_SETPOINTS: True,
        CONF_SETPOINT_INTERVAL: 30,
        CONF_SETPOINT_MIN_CHANGE: 2.0,
        CONF_CLIMATE: True,
    }
    settings = loaded_entry.runtime_data.write_settings
    assert settings.setpoints is True
    assert settings.climate is True
    assert settings.setpoint_interval.total_seconds() == 30 * 60
    assert settings.setpoint_min_change == 2.0

    # the forms are prefilled with the stored values
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 30}
    )
    assert result["step_id"] == "write"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["step_id"] == "setpoints"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert loaded_entry.options[CONF_SETPOINT_INTERVAL] == 30
    assert loaded_entry.options[CONF_CLIMATE] is True

    # switching write access off drops everything below it
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 30, CONF_ALLOW_WRITE: False}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry.options == {CONF_SCAN_INTERVAL: 30, CONF_ALLOW_WRITE: False}
    assert heat_pump.writes == []


async def test_options_flow_flow_source(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Either a flow sensor or a fixed flow rate can be set, not both."""
    base = {"scan_interval": 30, "allow_write": False}
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**base, "flow_sensor": "sensor.flow", "fixed_flow_rate": 20}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "one_flow_source"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**base, "fixed_flow_rate": 20}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded_entry.options == {**base, "fixed_flow_rate": 20.0}

    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**base, "flow_sensor": "sensor.flow"}
    )
    await hass.async_block_till_done()
    assert loaded_entry.options == {**base, "flow_sensor": "sensor.flow"}
