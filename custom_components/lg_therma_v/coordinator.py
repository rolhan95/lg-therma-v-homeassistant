"""Data update coordinator: polls the heat pump and writes verified values."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import math
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import VolumeFlowRateConverter

from .client import (
    ThermaVClient,
    ThermaVConnectionError,
    ThermaVError,
    ThermaVRegisterError,
    ThermaVVerifyError,
    WritableAddresses,
)
from .const import (
    CONF_ALLOW_WRITE,
    CONF_CLIMATE,
    CONF_EXPERIMENTAL_SETPOINTS,
    CONF_FIXED_FLOW_RATE,
    CONF_FLOW_SENSOR,
    CONF_SETPOINT_INTERVAL,
    CONF_SETPOINT_MIN_CHANGE,
    DEFAULT_SETPOINT_INTERVAL,
    DEFAULT_SETPOINT_MIN_CHANGE,
    DOMAIN,
    DROP_AFTER_REJECTIONS,
    MAX_BACKOFF_INTERVAL,
    REPROBE_INTERVAL,
    SPECIFIC_HEAT_WATER,
)
from .profiles import (
    NumberDef,
    Profile,
    RegisterBlock,
    RegisterType,
    SelectDef,
    SensorDef,
    SwitchDef,
)

_LOGGER = logging.getLogger(__name__)

type ThermaVConfigEntry = ConfigEntry[ThermaVCoordinator]

type RawData = dict[RegisterType, dict[int, int]]


# hass.data key: time of the last write per config entry and set point register.
# It lives outside the coordinator so that the write lock survives a reload
# of the config entry (for example after changing the options).
DATA_SETPOINT_WRITES = f"{DOMAIN}_setpoint_writes"


@dataclass(frozen=True, slots=True, kw_only=True)
class WriteSettings:
    """What the user allowed to be written, from the options of the entry."""

    # coils (switches)
    allow_write: bool = False
    # holding registers (set points and operating mode); needs allow_write
    setpoints: bool = False
    # climate entity; needs setpoints
    climate: bool = False
    setpoint_interval: timedelta = timedelta(minutes=DEFAULT_SETPOINT_INTERVAL)
    setpoint_min_change: float = DEFAULT_SETPOINT_MIN_CHANGE

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> WriteSettings:
        """Read the settings; each level only counts if the one before is on."""
        allow_write = bool(options.get(CONF_ALLOW_WRITE, False))
        setpoints = allow_write and bool(
            options.get(CONF_EXPERIMENTAL_SETPOINTS, False)
        )
        return cls(
            allow_write=allow_write,
            setpoints=setpoints,
            climate=setpoints and bool(options.get(CONF_CLIMATE, False)),
            setpoint_interval=timedelta(
                minutes=float(
                    options.get(CONF_SETPOINT_INTERVAL, DEFAULT_SETPOINT_INTERVAL)
                )
            ),
            setpoint_min_change=float(
                options.get(CONF_SETPOINT_MIN_CHANGE, DEFAULT_SETPOINT_MIN_CHANGE)
            ),
        )

    def writable_addresses(self, profile: Profile) -> WritableAddresses:
        """Return the addresses the client may write with these settings."""
        addresses: set[tuple[RegisterType, int]] = set()
        if self.allow_write:
            addresses.update(
                (RegisterType.COIL, switch.address) for switch in profile.switches
            )
        if self.setpoints:
            addresses.update(
                (RegisterType.HOLDING, number.address) for number in profile.numbers
            )
            addresses.update(
                (RegisterType.HOLDING, select.address) for select in profile.selects
            )
        return frozenset(addresses)


@dataclass(slots=True)
class ThermaVData:
    """Result of one poll cycle."""

    # raw values exactly as read, by table and address
    raw: RawData
    # decoded values by profile key; a key is missing if its register was not read
    values: dict[str, StateType] = field(default_factory=dict)
    # flow rate in l/min the thermal power is calculated with
    flow_rate: float | None = None
    # thermal power in kW including defrost phases (negative while defrosting)
    thermal_power: float | None = None
    defrosting: bool = False
    # energy counted since the coordinator was created, in kWh
    heat_energy: float = 0.0
    extracted_energy: float = 0.0


def decode_sensor(definition: SensorDef, raw: int) -> StateType:
    """Convert a raw 16 bit register value into the entity state."""
    if definition.options is not None:
        return definition.options.get(raw)
    value = raw - 0x10000 if definition.signed and raw >= 0x8000 else raw
    if definition.scale == 1.0:
        return value
    scaled = value * definition.scale
    if definition.min_valid is not None and scaled <= definition.min_valid:
        return None
    return round(scaled, 4)


def thermal_power_kw(
    flow_l_min: StateType, outlet_c: StateType, inlet_c: StateType
) -> float | None:
    """Return the thermal power in kW.

    flow [l/min] * (outlet - inlet) [K] * 4.186 [kJ/(kg*K)] / 60 [s/min],
    with water at about 1 kg/l.
    """
    if (
        not isinstance(flow_l_min, (int, float))
        or not isinstance(outlet_c, (int, float))
        or not isinstance(inlet_c, (int, float))
    ):
        return None
    return flow_l_min * (outlet_c - inlet_c) * SPECIFIC_HEAT_WATER / 60


class ThermaVCoordinator(DataUpdateCoordinator[ThermaVData]):
    """Polls all register blocks of the profile, one request at a time."""

    config_entry: ThermaVConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ThermaVConfigEntry,
        client: ThermaVClient,
        profile: Profile,
        scan_interval: int,
        *,
        write_settings: WriteSettings | None = None,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.profile = profile
        self.write_settings = write_settings or WriteSettings()
        self._sensor_defs = {sensor.key: sensor for sensor in profile.sensors}
        self._base_interval = scan_interval
        self._plan: list[RegisterBlock] = list(profile.blocks)
        # addresses that are no longer read: rejected in several cycles in a row
        self.unsupported: dict[RegisterType, set[int]] = {}
        # addresses the heat pump rejected lately: number of cycles in a row
        self._rejections: dict[tuple[RegisterType, int], int] = {}
        # largest request the heat pump accepts, per block of the profile
        self._max_block_count: dict[RegisterBlock, int] = {}
        self._next_reprobe: datetime | None = None
        self.consecutive_failures = 0
        # one write at a time per set point register (number and climate)
        self._setpoint_locks: dict[int, asyncio.Lock] = {}
        # the read_register service runs one call at a time
        self.service_read_active = False
        # energy integration
        self._heat_energy = 0.0
        self._extracted_energy = 0.0
        self._last_power: float | None = None
        self._last_power_time: datetime | None = None
        # longer gaps than this are not integrated (no data, no energy)
        self._max_gap = max(3 * scan_interval, 180)

    @property
    def max_gap(self) -> float:
        """Return the longest time between two cycles that is still counted."""
        return self._max_gap

    @property
    def plan(self) -> list[RegisterBlock]:
        """Return the blocks that are read in every cycle."""
        return list(self._plan)

    @property
    def rejected(self) -> dict[RegisterType, set[int]]:
        """Return the addresses rejected lately that are still being read."""
        result: dict[RegisterType, set[int]] = {}
        for register_type, address in self._rejections:
            result.setdefault(register_type, set()).add(address)
        return result

    async def _async_update_data(self) -> ThermaVData:
        try:
            raw = await self._read_all()
        except ThermaVConnectionError as err:
            self._register_failure()
            raise UpdateFailed(str(err)) from err
        except ThermaVRegisterError as err:
            # A temporary Modbus exception (device busy, gateway error, ...).
            self._register_failure()
            raise UpdateFailed(str(err)) from err

        if not any(raw.values()):
            self._register_failure()
            raise UpdateFailed("The heat pump did not return any register")

        if self.consecutive_failures:
            self.consecutive_failures = 0
            self.update_interval = timedelta(seconds=self._base_interval)
        return self._build_data(raw)

    def _register_failure(self) -> None:
        """Back off: double the poll interval with every failed cycle."""
        self.consecutive_failures += 1
        self._last_power = None
        self._last_power_time = None
        seconds = min(
            self._base_interval * 2 ** min(self.consecutive_failures, 10),
            MAX_BACKOFF_INTERVAL,
        )
        self.update_interval = timedelta(seconds=seconds)

    async def _read_all(self) -> RawData:
        raw: RawData = {register_type: {} for register_type in RegisterType}
        rejected: set[tuple[RegisterType, int]] = set()
        oversized: list[RegisterBlock] = []
        for block in list(self._plan):
            try:
                values = await self.client.async_read(
                    block.register_type, block.start, block.count
                )
            except ThermaVRegisterError as err:
                if not err.unsupported:
                    raise
                if block.count == 1:
                    rejected.add((block.register_type, block.start))
                    continue
                answered, block_rejected = await self._probe_block(block)
                raw[block.register_type].update(answered)
                rejected.update(block_rejected)
                if not block_rejected:
                    oversized.append(block)
                continue
            raw[block.register_type].update(
                {block.start + offset: value for offset, value in enumerate(values)}
            )
        if not any(raw.values()):
            # Not a single value: a temporary failure. The plan stays as it is,
            # so one bad cycle can never empty it.
            return raw
        self._update_plan(rejected, oversized)
        await self._reprobe_dropped(raw)
        return raw

    async def _probe_block(
        self, block: RegisterBlock
    ) -> tuple[dict[int, int], set[tuple[RegisterType, int]]]:
        """Read every address of a rejected block on its own.

        Returns the values of the addresses that answered and the addresses
        the heat pump rejected.
        """
        answered: dict[int, int] = {}
        rejected: set[tuple[RegisterType, int]] = set()
        for address in range(block.start, block.start + block.count):
            try:
                values = await self.client.async_read(block.register_type, address, 1)
            except ThermaVRegisterError as err:
                if not err.unsupported:
                    raise
                rejected.add((block.register_type, address))
            else:
                answered[address] = values[0]
        return answered, rejected

    def _update_plan(
        self,
        rejected: set[tuple[RegisterType, int]],
        oversized: list[RegisterBlock],
    ) -> None:
        """Adapt the plan to what the heat pump answered in this cycle.

        A rejected address is read on its own in the next cycles. Only after
        DROP_AFTER_REJECTIONS rejections in a row it is taken out of the plan;
        an answer in between puts it back into its block. A single reply (or a
        forged one on the unencrypted link) therefore changes nothing for good.
        """
        changed = False
        for block in oversized:
            # Every address answers, but not in one request: halve the block.
            profile_block = self._profile_block(block)
            self._max_block_count[profile_block] = max(1, block.count // 2)
            changed = True
            _LOGGER.warning(
                "The heat pump rejected %s %s-%s as one request although every "
                "address answers; the block is read in smaller parts",
                block.register_type.value,
                block.start,
                block.start + block.count - 1,
            )

        for key in [key for key in self._rejections if key not in rejected]:
            # was read on its own in this cycle and answered
            del self._rejections[key]
            changed = True

        dropped: dict[RegisterType, list[int]] = {}
        for key in rejected:
            count = self._rejections.get(key, 0) + 1
            if count >= DROP_AFTER_REJECTIONS:
                self._rejections.pop(key, None)
                self.unsupported.setdefault(key[0], set()).add(key[1])
                dropped.setdefault(key[0], []).append(key[1])
                changed = True
            else:
                changed = changed or key not in self._rejections
                self._rejections[key] = count

        for register_type, addresses in dropped.items():
            _LOGGER.warning(
                "The heat pump rejected %s register(s) %s in %s cycles in a row; "
                "they are only tried again every %s minutes. Entities that "
                "depend on them stay unavailable until they answer",
                register_type.value,
                ", ".join(str(address) for address in sorted(addresses)),
                DROP_AFTER_REJECTIONS,
                REPROBE_INTERVAL // 60,
            )
        if dropped and self._next_reprobe is None:
            self._next_reprobe = dt_util.utcnow() + timedelta(seconds=REPROBE_INTERVAL)
        if changed:
            self._rebuild_plan()

    def _profile_block(self, block: RegisterBlock) -> RegisterBlock:
        """Return the block of the profile a block of the plan belongs to."""
        for candidate in self.profile.blocks:
            if (
                candidate.register_type is block.register_type
                and candidate.start <= block.start < candidate.start + candidate.count
            ):
                return candidate
        raise ValueError(f"{block} is not part of the profile")

    def _rebuild_plan(self) -> None:
        """Build the plan from the profile and what is known about the device."""
        plan: list[RegisterBlock] = []
        for block in self.profile.blocks:
            register_type = block.register_type
            limit = self._max_block_count.get(block, block.count)
            dropped = self.unsupported.get(register_type, set())
            run: list[int] = []

            def flush(
                run: list[int] = run,
                register_type: RegisterType = register_type,
                limit: int = limit,
            ) -> None:
                for index in range(0, len(run), limit):
                    part = run[index : index + limit]
                    plan.append(RegisterBlock(register_type, part[0], len(part)))
                run.clear()

            for address in range(block.start, block.start + block.count):
                if address in dropped:
                    flush()
                elif (register_type, address) in self._rejections:
                    flush()
                    plan.append(RegisterBlock(register_type, address, 1))
                else:
                    run.append(address)
            flush()
        self._plan = plan

    async def _reprobe_dropped(self, raw: RawData) -> None:
        """Try the addresses that are no longer read once in a while.

        An address that answers again goes back into the plan. So an address
        is never lost until the next reload, whatever made the heat pump (or
        somebody on the link) reject it.
        """
        if self._next_reprobe is None or dt_util.utcnow() < self._next_reprobe:
            return
        restored = False
        try:
            for register_type, addresses in self.unsupported.items():
                for address in sorted(addresses):
                    try:
                        values = await self.client.async_read(register_type, address, 1)
                    except ThermaVRegisterError as err:
                        if not err.unsupported:
                            raise
                        continue
                    addresses.discard(address)
                    raw[register_type][address] = values[0]
                    restored = True
        except ThermaVError as err:
            # The cycle itself has its values; the check is repeated next time.
            _LOGGER.debug("Checking the rejected registers again failed: %s", err)
        self.unsupported = {
            register_type: addresses
            for register_type, addresses in self.unsupported.items()
            if addresses
        }
        self._next_reprobe = (
            dt_util.utcnow() + timedelta(seconds=REPROBE_INTERVAL)
            if self.unsupported
            else None
        )
        if restored:
            self._rebuild_plan()
            _LOGGER.info("Registers the heat pump rejected before answer again")

    def _build_data(self, raw: RawData) -> ThermaVData:
        profile = self.profile
        values: dict[str, StateType] = {}
        for sensor in profile.sensors:
            raw_value = raw[sensor.register_type].get(sensor.address)
            if raw_value is not None:
                values[sensor.key] = decode_sensor(sensor, raw_value)
        for binary in profile.binary_sensors:
            raw_value = raw[binary.register_type].get(binary.address)
            if raw_value is not None:
                values[binary.key] = bool(raw_value)

        if (
            values.get(profile.flow_rate_key) == 0
            and values.get(profile.water_pump_key) is True
        ):
            # The pump runs, so 0 is not a measurement: the value is unknown.
            values[profile.flow_rate_key] = None

        flow_rate = self._flow_rate(values)
        power = thermal_power_kw(
            flow_rate,
            values.get(profile.outlet_temperature_key),
            values.get(profile.inlet_temperature_key),
        )
        self._integrate(power)
        return ThermaVData(
            raw=raw,
            values=values,
            flow_rate=flow_rate,
            thermal_power=power,
            defrosting=values.get(profile.defrost_key) is True,
            heat_energy=self._heat_energy,
            extracted_energy=self._extracted_energy,
        )

    @property
    def flow_source(self) -> str:
        """Return where the flow rate of the calculation comes from."""
        options = self.config_entry.options
        if options.get(CONF_FLOW_SENSOR):
            return "sensor"
        if options.get(CONF_FIXED_FLOW_RATE):
            return "fixed"
        return "heat_pump"

    def _flow_rate(self, values: dict[str, StateType]) -> float | None:
        """Return the flow rate in l/min for the thermal power.

        A sensor or a fixed value from the options replaces the value of the
        heat pump completely; the sources are never mixed.
        """
        options = self.config_entry.options
        source = self.flow_source
        if source == "sensor":
            return self._external_flow_rate(options[CONF_FLOW_SENSOR])
        if source == "fixed":
            pump = values.get(self.profile.water_pump_key)
            if not isinstance(pump, bool):
                return None
            return float(options[CONF_FIXED_FLOW_RATE]) if pump else 0.0
        value = values.get(self.profile.flow_rate_key)
        return float(value) if isinstance(value, (int, float)) else None

    def _external_flow_rate(self, entity_id: str) -> float | None:
        """Return the state of the external flow sensor in l/min."""
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if (
            not math.isfinite(value)
            or value < 0
            or unit not in VolumeFlowRateConverter.VALID_UNITS
        ):
            return None
        return VolumeFlowRateConverter.convert(
            value, unit, UnitOfVolumeFlowRate.LITERS_PER_MINUTE
        )

    def _integrate(self, power: float | None) -> None:
        """Add the energy since the last cycle (trapezoidal rule).

        Heat delivered to the water counts into ``heat_energy``. Heat taken
        out of the water (outlet colder than inlet, as during defrost or
        cooling) counts into ``extracted_energy``. Both only ever increase.
        """
        now = dt_util.utcnow()
        if (
            power is not None
            and self._last_power is not None
            and self._last_power_time is not None
        ):
            seconds = (now - self._last_power_time).total_seconds()
            if 0 < seconds <= self._max_gap:
                energy = (self._last_power + power) / 2 * seconds / 3600
                if energy >= 0:
                    self._heat_energy += energy
                else:
                    self._extracted_energy -= energy
        self._last_power = power
        self._last_power_time = now if power is not None else None

    # ---- Writing ----

    @property
    def switch_keys(self) -> set[str]:
        """Return the keys that are shown as switches instead of binary sensors."""
        if not self.write_settings.allow_write:
            return set()
        return {switch.key for switch in self.profile.switches}

    @property
    def number_keys(self) -> set[str]:
        """Return the keys that are shown as numbers instead of sensors."""
        if not self.write_settings.setpoints:
            return set()
        return {number.key for number in self.profile.numbers}

    @property
    def select_keys(self) -> set[str]:
        """Return the keys that are shown as selects instead of sensors."""
        if not self.write_settings.setpoints:
            return set()
        return {select.key for select in self.profile.selects}

    def number_limits(self, definition: NumberDef) -> tuple[float, float]:
        """Return the limits of a set point that apply right now."""
        values = self.data.values if self.data else {}
        for limits in definition.conditional_limits:
            if values.get(limits.key) == limits.value:
                return limits.min_value, limits.max_value
        return definition.min_value, definition.max_value

    def setpoint_locked_until(self, definition: NumberDef) -> datetime | None:
        """Return until when a set point may not be written again, if locked."""
        last = self._setpoint_writes.get(definition.address)
        if last is None:
            return None
        until = last + self.write_settings.setpoint_interval
        return until if until > dt_util.utcnow() else None

    @property
    def _setpoint_writes(self) -> dict[int, datetime]:
        store: dict[str, dict[int, datetime]] = self.hass.data.setdefault(
            DATA_SETPOINT_WRITES, {}
        )
        return store.setdefault(self.config_entry.entry_id, {})

    async def async_write_switch(self, definition: SwitchDef, on: bool) -> None:
        """Switch a coil and verify it."""
        await self._async_write(RegisterType.COIL, definition.address, int(on))

    async def async_write_select(self, definition: SelectDef, option: str) -> None:
        """Write the raw value of an option and verify it."""
        if option not in definition.options:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_option",
                translation_placeholders={"option": option},
            )
        await self._async_write(
            RegisterType.HOLDING, definition.address, definition.options[option]
        )

    async def async_write_number(self, definition: NumberDef, value: float) -> None:
        """Write a set point if limits, minimum change and write lock allow it.

        Does nothing if the heat pump already has this value.

        The checks and the write are one step per register: a second call for
        the same register (the number and the climate entity share it) waits
        until the first one is done and is then checked against its result.
        """
        lock = self._setpoint_locks.setdefault(definition.address, asyncio.Lock())
        async with lock:
            await self._async_write_number(definition, value)

    async def _async_write_number(self, definition: NumberDef, value: float) -> None:
        """Check and write a set point. The caller holds the register lock."""
        sensor = self._sensor_defs[definition.key]
        minimum, maximum = self.number_limits(definition)
        if not minimum <= value <= maximum:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="setpoint_out_of_range",
                translation_placeholders={
                    "value": f"{value:g}",
                    "min": f"{minimum:g}",
                    "max": f"{maximum:g}",
                },
            )
        raw = round(value / sensor.scale) & 0xFFFF
        current = self.data.values.get(definition.key) if self.data else None
        if isinstance(current, (int, float)):
            change = abs(value - current)
            if change < sensor.scale / 2:
                return
            if change < self.write_settings.setpoint_min_change:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="setpoint_change_too_small",
                    translation_placeholders={
                        "current": f"{current:g}",
                        "min_change": f"{self.write_settings.setpoint_min_change:g}",
                    },
                )
        if (until := self.setpoint_locked_until(definition)) is not None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="setpoint_locked",
                translation_placeholders={
                    "minutes": f"{self.write_settings.setpoint_interval.total_seconds() / 60:g}",
                    "time": dt_util.as_local(until).strftime("%H:%M"),
                },
            )
        await self._async_write(
            RegisterType.HOLDING, definition.address, raw, setpoint=True
        )

    async def _async_write(
        self,
        register_type: RegisterType,
        address: int,
        raw: int,
        *,
        setpoint: bool = False,
    ) -> None:
        """Write one value, verify it and show it without waiting for a poll.

        If the heat pump rejects the write or the value read back differs, a
        repair issue is created and an error is raised. The issue disappears
        with the next successful write of the same register.
        """
        register = f"{register_type.value} {address}"
        issue_id = self.write_issue_id(register_type, address)
        try:
            await self.client.async_write(register_type, address, raw)
        except ThermaVVerifyError as err:
            if setpoint:
                self._setpoint_writes[address] = dt_util.utcnow()
            placeholders = {
                "register": register,
                "expected": str(err.expected),
                "actual": str(err.actual),
            }
            self._create_write_issue(issue_id, "write_mismatch", placeholders)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_mismatch",
                translation_placeholders=placeholders,
            ) from err
        except ThermaVRegisterError as err:
            if setpoint:
                self._setpoint_writes[address] = dt_util.utcnow()
            placeholders = {"register": register, "code": str(err.code)}
            self._create_write_issue(issue_id, "write_rejected", placeholders)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_rejected",
                translation_placeholders=placeholders,
            ) from err
        except ThermaVConnectionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"register": register, "error": str(err)},
            ) from err

        if setpoint:
            self._setpoint_writes[address] = dt_util.utcnow()
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        self._apply_written_value(register_type, address, raw)

    def write_issue_id(self, register_type: RegisterType, address: int) -> str:
        """Return the id of the repair issue of one register."""
        return f"write_{self.config_entry.entry_id}_{register_type.value}_{address}"

    def _create_write_issue(
        self, issue_id: str, translation_key: str, placeholders: dict[str, str]
    ) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=translation_key,
            translation_placeholders={
                "name": self.config_entry.title,
                **placeholders,
            },
        )

    def _apply_written_value(
        self, register_type: RegisterType, address: int, raw: int
    ) -> None:
        """Put a verified value into the current data and update the entities."""
        data = self.data
        if data is None:
            return
        data.raw[register_type][address] = raw
        for sensor in self.profile.sensors:
            if sensor.register_type is register_type and sensor.address == address:
                data.values[sensor.key] = decode_sensor(sensor, raw)
        for binary in self.profile.binary_sensors:
            if binary.register_type is register_type and binary.address == address:
                data.values[binary.key] = bool(raw)
        self.async_update_listeners()
