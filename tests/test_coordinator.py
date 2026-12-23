"""Tests for polling, decoding, fallback and reconnect backoff."""

from __future__ import annotations

from types import SimpleNamespace

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lg_therma_v.const import REPROBE_INTERVAL
from custom_components.lg_therma_v.coordinator import decode_sensor
from custom_components.lg_therma_v.profiles import PROFILES, RegisterBlock, RegisterType

from .common import advance, entity_id, state_of
from .conftest import FakeHeatPump

PROFILE = PROFILES["therma_v_r32_2021"]
SENSORS = {sensor.key: sensor for sensor in PROFILE.sensors}

FULL_CYCLE = [
    ("coil", 0, 3, 1),
    ("discrete", 0, 14, 1),
    ("input", 0, 14, 1),
    ("input", 16, 9, 1),
    ("holding", 0, 10, 1),
]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0, 0.0),
        (215, 21.5),
        (65486, -5.0),  # 0xFFCE
        (65535, -0.1),  # 0xFFFF
        (65336, -20.0),
        (32767, 3276.7),
        (64887, None),  # -64.9 °C: sensor not connected
        (32768, None),  # -3276.8 °C: sensor not connected
    ],
)
def test_negative_temperature_scaling(raw: int, expected: float | None) -> None:
    """Temperatures are signed 16 bit values with 0.1 °C resolution."""
    assert decode_sensor(SENSORS["outdoor_temperature"], raw) == expected


def test_signed_offset_and_enum_decoding() -> None:
    """Signed values without scale and enums are decoded."""
    assert decode_sensor(SENSORS["auto_mode_offset_circuit1"], 65534) == -2
    assert decode_sensor(SENSORS["auto_mode_offset_circuit1"], 5) == 5
    assert decode_sensor(SENSORS["operation_state"], 2) == "heating"
    assert decode_sensor(SENSORS["operation_mode"], 3) == "auto"
    # a value no source documents stays unknown instead of being guessed
    assert decode_sensor(SENSORS["operation_mode"], 1) is None
    # unsigned values are not sign-converted
    assert decode_sensor(SENSORS["flow_rate"], 40000) == 4000.0


def test_profile_blocks_cover_all_entities() -> None:
    """Every register of an entity is part of exactly one block."""
    covered: dict[tuple[RegisterType, int], int] = {}
    for block in PROFILE.blocks:
        for address in range(block.start, block.start + block.count):
            key = (block.register_type, address)
            covered[key] = covered.get(key, 0) + 1
    assert all(count == 1 for count in covered.values())
    for definition in (*PROFILE.sensors, *PROFILE.binary_sensors):
        assert (definition.register_type, definition.address) in covered
    keys = [d.key for d in (*PROFILE.sensors, *PROFILE.binary_sensors)]
    assert len(keys) == len(set(keys))


async def test_values_after_setup(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """All default entities show the decoded values."""
    entry = loaded_entry
    assert entry.state is ConfigEntryState.LOADED

    assert state_of(hass, entry, "sensor", "outdoor_temperature") == "-5.0"
    assert state_of(hass, entry, "sensor", "water_inlet_temperature") == "30.1"
    assert state_of(hass, entry, "sensor", "water_outlet_temperature") == "35.2"
    assert state_of(hass, entry, "sensor", "dhw_tank_temperature") == "48.0"
    assert state_of(hass, entry, "sensor", "room_temperature") == "21.5"
    assert state_of(hass, entry, "sensor", "flow_rate") == "20.0"
    assert state_of(hass, entry, "sensor", "water_pressure") == "1.5"
    assert state_of(hass, entry, "sensor", "compressor_frequency") == "45"
    compressor = hass.states.get(
        entity_id(hass, entry, "sensor", "compressor_frequency")
    )
    assert compressor.attributes["unit_of_measurement"] == "rps"
    assert "device_class" not in compressor.attributes
    assert state_of(hass, entry, "sensor", "error_code") == "0"
    assert state_of(hass, entry, "sensor", "operation_state") == "heating"
    assert state_of(hass, entry, "sensor", "operation_mode") == "heat"
    assert state_of(hass, entry, "sensor", "control_method") == "water_outlet"
    assert state_of(hass, entry, "sensor", "target_temperature_circuit1") == "35.0"
    assert state_of(hass, entry, "sensor", "auto_mode_offset_circuit1") == "-2"
    assert state_of(hass, entry, "sensor", "dhw_target_temperature") == "48.0"

    assert state_of(hass, entry, "binary_sensor", "water_pump") == STATE_ON
    assert state_of(hass, entry, "binary_sensor", "compressor") == STATE_ON
    assert state_of(hass, entry, "binary_sensor", "defrost") == STATE_OFF
    assert state_of(hass, entry, "binary_sensor", "error") == STATE_OFF
    assert state_of(hass, entry, "binary_sensor", "heating_cooling_enabled") == STATE_ON
    assert state_of(hass, entry, "binary_sensor", "dhw_enabled") == STATE_ON
    assert state_of(hass, entry, "binary_sensor", "silent_mode") == STATE_OFF


async def test_blocks_are_read_one_at_a_time(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """One cycle is five block requests, never two at the same time."""
    assert heat_pump.reads == FULL_CYCLE

    heat_pump.reads.clear()
    await advance(hass, freezer, 30)
    assert heat_pump.reads == FULL_CYCLE
    assert heat_pump.max_in_flight == 1
    # one connection is reused for all cycles
    assert len(heat_pump.clients) == 1


async def test_poll_interval_from_options(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Nothing is read before the poll interval has passed."""
    heat_pump.reads.clear()
    await advance(hass, freezer, 20)
    assert heat_pump.reads == []
    await advance(hass, freezer, 11)
    assert heat_pump.reads == FULL_CYCLE


async def test_rejected_block_falls_back_to_supported_addresses(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """If the device rejects an address, the rest of the block is still read.

    The address is tried on its own for three cycles before it is given up.
    """
    heat_pump.illegal.add(("input", 8))  # this model has no flow rate register

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data

    # first cycle: the block, then every address once
    assert heat_pump.reads[2:17] == [
        ("input", 0, 14, 1),
        *[("input", address, 1, 1) for address in range(14)],
    ]
    # one rejection is not enough to give the address up
    assert coordinator.unsupported == {}
    assert coordinator.rejected == {RegisterType.INPUT: {8}}
    assert coordinator.plan == [
        RegisterBlock(RegisterType.COIL, 0, 3),
        RegisterBlock(RegisterType.DISCRETE, 0, 14),
        RegisterBlock(RegisterType.INPUT, 0, 8),
        RegisterBlock(RegisterType.INPUT, 8, 1),
        RegisterBlock(RegisterType.INPUT, 9, 5),
        RegisterBlock(RegisterType.INPUT, 16, 9),
        RegisterBlock(RegisterType.HOLDING, 0, 10),
    ]

    assert state_of(hass, config_entry, "sensor", "flow_rate") == STATE_UNAVAILABLE
    assert state_of(hass, config_entry, "sensor", "outdoor_temperature") == "-5.0"
    assert state_of(hass, config_entry, "sensor", "thermal_power") == STATE_UNKNOWN

    # second cycle: the address is asked again, on its own
    heat_pump.reads.clear()
    await advance(hass, freezer, 30)
    assert ("input", 8, 1, 1) in heat_pump.reads
    assert len(heat_pump.reads) == 7
    assert coordinator.unsupported == {}

    # third rejection in a row: now it is no longer read
    await advance(hass, freezer, 30)
    assert coordinator.unsupported == {RegisterType.INPUT: {8}}
    assert coordinator.rejected == {}

    heat_pump.reads.clear()
    await advance(hass, freezer, 30)
    assert heat_pump.reads == [
        ("coil", 0, 3, 1),
        ("discrete", 0, 14, 1),
        ("input", 0, 8, 1),
        ("input", 9, 5, 1),
        ("input", 16, 9, 1),
        ("holding", 0, 10, 1),
    ]
    assert state_of(hass, config_entry, "sensor", "outdoor_temperature") == "-5.0"


async def test_single_rejection_does_not_change_the_plan_for_good(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """An address that is rejected once and then answers again stays."""
    coordinator = loaded_entry.runtime_data
    heat_pump.illegal.update({("input", 8), ("discrete", 13), ("input", 0)})
    await advance(hass, freezer, 30)
    assert coordinator.last_update_success
    assert coordinator.rejected == {
        RegisterType.INPUT: {0, 8},
        RegisterType.DISCRETE: {13},
    }
    assert state_of(hass, loaded_entry, "sensor", "flow_rate") == STATE_UNAVAILABLE
    assert state_of(hass, loaded_entry, "binary_sensor", "error") == STATE_UNAVAILABLE

    # rejected a second time, still not given up
    await advance(hass, freezer, 30)
    assert coordinator.unsupported == {}

    heat_pump.illegal.clear()
    await advance(hass, freezer, 30)
    assert coordinator.rejected == {}
    assert coordinator.unsupported == {}
    assert coordinator.plan == list(PROFILE.blocks)
    assert state_of(hass, loaded_entry, "sensor", "flow_rate") == "20.0"
    assert state_of(hass, loaded_entry, "binary_sensor", "error") == STATE_OFF

    heat_pump.reads.clear()
    await advance(hass, freezer, 30)
    assert heat_pump.reads == FULL_CYCLE


async def test_cycle_without_any_value_never_empties_the_plan(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """If every address is rejected, the cycle fails and the plan stays."""
    coordinator = loaded_entry.runtime_data
    heat_pump.exception_code = 2  # "illegal data address" for every request
    for _ in range(5):
        await advance(hass, freezer, coordinator.update_interval.total_seconds())
        assert not coordinator.last_update_success
        assert coordinator.unsupported == {}
        assert coordinator.rejected == {}
        assert coordinator.plan == list(PROFILE.blocks)
    # failed cycles back off like a lost connection
    assert coordinator.update_interval.total_seconds() == 300
    assert state_of(hass, loaded_entry, "sensor", "error_code") == STATE_UNAVAILABLE

    heat_pump.exception_code = None
    await advance(hass, freezer, 300)
    assert coordinator.last_update_success
    assert coordinator.plan == list(PROFILE.blocks)
    assert state_of(hass, loaded_entry, "sensor", "error_code") == "0"
    heat_pump.reads.clear()
    await advance(hass, freezer, 30)
    assert heat_pump.reads == FULL_CYCLE


async def test_given_up_address_is_tried_again_and_comes_back(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Addresses that are no longer read are checked again once an hour."""
    coordinator = loaded_entry.runtime_data
    heat_pump.illegal.update({("input", 8), ("holding", 9)})
    for _ in range(3):
        await advance(hass, freezer, 30)
    assert coordinator.unsupported == {
        RegisterType.INPUT: {8},
        RegisterType.HOLDING: {9},
    }

    # still rejected at the first check: they stay out, the cycle succeeds
    heat_pump.reads.clear()
    await advance(hass, freezer, REPROBE_INTERVAL)
    assert coordinator.last_update_success
    assert sorted(heat_pump.reads[-2:]) == [("holding", 9, 1, 1), ("input", 8, 1, 1)]
    assert coordinator.unsupported == {
        RegisterType.INPUT: {8},
        RegisterType.HOLDING: {9},
    }

    # between two checks they are not asked
    heat_pump.illegal.clear()
    heat_pump.reads.clear()
    await advance(hass, freezer, 30)
    assert ("input", 8, 1, 1) not in heat_pump.reads
    assert state_of(hass, loaded_entry, "sensor", "flow_rate") == STATE_UNAVAILABLE

    await advance(hass, freezer, REPROBE_INTERVAL)
    assert coordinator.unsupported == {}
    assert coordinator.plan == list(PROFILE.blocks)
    assert state_of(hass, loaded_entry, "sensor", "flow_rate") == "20.0"

    heat_pump.reads.clear()
    await advance(hass, freezer, 30)
    assert heat_pump.reads == FULL_CYCLE


async def test_failed_check_of_given_up_addresses_keeps_the_cycle(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A temporary error while checking again does not fail the poll cycle."""
    coordinator = loaded_entry.runtime_data
    heat_pump.illegal.add(("input", 8))
    for _ in range(3):
        await advance(hass, freezer, 30)
    assert coordinator.unsupported == {RegisterType.INPUT: {8}}

    # "device busy" for the single address only
    original = heat_pump.read

    def read(table: str, address: int, count: int, device_id: int):
        if (table, address, count) == ("input", 8, 1):
            heat_pump.reads.append((table, address, count, device_id))
            return SimpleNamespace(isError=lambda: True, exception_code=6)
        return original(table, address, count, device_id)

    heat_pump.read = read
    await advance(hass, freezer, REPROBE_INTERVAL)
    assert coordinator.last_update_success
    assert coordinator.unsupported == {RegisterType.INPUT: {8}}
    assert state_of(hass, loaded_entry, "sensor", "outdoor_temperature") == "-5.0"


async def test_block_too_large_for_the_device_is_read_in_smaller_parts(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A block is halved until the device accepts it; no address is given up."""
    coordinator = loaded_entry.runtime_data
    heat_pump.max_count = 4
    for _ in range(4):
        await advance(hass, freezer, 30)
        assert coordinator.last_update_success
        assert state_of(hass, loaded_entry, "sensor", "outdoor_temperature") == "-5.0"
    assert coordinator.unsupported == {}
    assert coordinator.rejected == {}

    # the plan converged: every request fits, nothing is asked twice
    heat_pump.reads.clear()
    await advance(hass, freezer, 30)
    assert all(count <= 4 for _, _, count, _ in heat_pump.reads)
    covered = [
        (table, address)
        for table, start, count, _ in heat_pump.reads
        for address in range(start, start + count)
    ]
    assert len(covered) == len(set(covered)) == 50
    assert heat_pump.reads == [
        (block.register_type.value, block.start, block.count, 1)
        for block in coordinator.plan
    ]


async def test_connection_loss_backoff_and_recovery(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Entities become unavailable, the interval grows, then all recovers."""
    entry = loaded_entry
    coordinator = entry.runtime_data
    assert coordinator.update_interval.total_seconds() == 30

    heat_pump.respond = False
    await advance(hass, freezer, 30)
    assert state_of(hass, entry, "sensor", "outdoor_temperature") == STATE_UNAVAILABLE
    assert state_of(hass, entry, "binary_sensor", "compressor") == STATE_UNAVAILABLE
    assert state_of(hass, entry, "sensor", "thermal_energy") == STATE_UNAVAILABLE
    assert coordinator.update_interval.total_seconds() == 60
    # the dead connection was closed, the next cycle opens a new one
    assert heat_pump.clients[0].closed

    intervals = []
    for _ in range(4):
        await advance(hass, freezer, coordinator.update_interval.total_seconds())
        intervals.append(coordinator.update_interval.total_seconds())
    assert intervals == [120, 240, 300, 300]

    # a failed cycle stops after the first unanswered request
    heat_pump.reads.clear()
    await advance(hass, freezer, 300)
    assert heat_pump.reads == [("coil", 0, 3, 1)]

    heat_pump.respond = True
    await advance(hass, freezer, 300)
    assert state_of(hass, entry, "sensor", "outdoor_temperature") == "-5.0"
    assert coordinator.update_interval.total_seconds() == 30
    assert coordinator.consecutive_failures == 0


async def test_gateway_not_reachable_backoff(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A gateway that refuses the connection is handled like a silent device."""
    heat_pump.respond = False
    await advance(hass, freezer, 30)
    heat_pump.connect_ok = False
    heat_pump.reads.clear()
    await advance(hass, freezer, 60)
    assert heat_pump.reads == []
    assert loaded_entry.runtime_data.update_interval.total_seconds() == 120
    assert (
        state_of(hass, loaded_entry, "sensor", "outdoor_temperature")
        == STATE_UNAVAILABLE
    )


async def test_temporary_modbus_exception_marks_nothing_unsupported(
    hass: HomeAssistant,
    heat_pump: FakeHeatPump,
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """'Device busy' fails the cycle but keeps the register plan."""
    coordinator = loaded_entry.runtime_data
    heat_pump.exception_code = 6
    await advance(hass, freezer, 30)
    assert not coordinator.last_update_success
    assert coordinator.unsupported == {}
    assert coordinator.plan == list(PROFILE.blocks)

    heat_pump.exception_code = None
    await advance(hass, freezer, 60)
    assert coordinator.last_update_success
    assert state_of(hass, loaded_entry, "sensor", "outdoor_temperature") == "-5.0"


async def test_setup_retries_when_heat_pump_is_offline(
    hass: HomeAssistant, heat_pump: FakeHeatPump, config_entry: MockConfigEntry
) -> None:
    """Without a connection the entry is retried and the client is closed."""
    heat_pump.connect_ok = False
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert all(not client.connected for client in heat_pump.clients)


async def test_unknown_profile_fails_setup(
    hass: HomeAssistant, heat_pump: FakeHeatPump
) -> None:
    """An entry with a profile that no longer exists is not set up."""
    entry = MockConfigEntry(
        domain="lg_therma_v",
        data={
            "connection_type": "tcp",
            "slave_id": 1,
            "profile": "does_not_exist",
            "host": "192.0.2.10",
            "port": 502,
        },
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert heat_pump.reads == []


async def test_unload_closes_connection(
    hass: HomeAssistant, heat_pump: FakeHeatPump, loaded_entry: MockConfigEntry
) -> None:
    """Unloading the entry closes the Modbus connection."""
    assert await hass.config_entries.async_unload(loaded_entry.entry_id)
    await hass.async_block_till_done()
    assert loaded_entry.state is ConfigEntryState.NOT_LOADED
    assert heat_pump.clients[0].closed
