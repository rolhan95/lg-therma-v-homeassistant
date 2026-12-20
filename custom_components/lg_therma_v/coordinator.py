"""Data update coordinator: polls the heat pump block by block."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import ThermaVClient, ThermaVConnectionError, ThermaVRegisterError
from .const import DOMAIN, MAX_BACKOFF_INTERVAL, SPECIFIC_HEAT_WATER
from .profiles import Profile, RegisterBlock, RegisterType, SensorDef

_LOGGER = logging.getLogger(__name__)

type ThermaVConfigEntry = ConfigEntry[ThermaVCoordinator]

type RawData = dict[RegisterType, dict[int, int]]


@dataclass(slots=True)
class ThermaVData:
    """Result of one poll cycle."""

    # raw values exactly as read, by table and address
    raw: RawData
    # decoded values by profile key; a key is missing if its register was not read
    values: dict[str, StateType] = field(default_factory=dict)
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


def _contiguous_blocks(
    register_type: RegisterType, addresses: list[int]
) -> list[RegisterBlock]:
    """Group sorted addresses into blocks without gaps."""
    blocks: list[RegisterBlock] = []
    start = previous = None
    for address in addresses:
        if start is None:
            start = previous = address
        elif address == previous + 1:
            previous = address
        else:
            blocks.append(RegisterBlock(register_type, start, previous - start + 1))
            start = previous = address
    if start is not None and previous is not None:
        blocks.append(RegisterBlock(register_type, start, previous - start + 1))
    return blocks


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
        self._base_interval = scan_interval
        self._plan: list[RegisterBlock] = list(profile.blocks)
        self.unsupported: dict[RegisterType, set[int]] = {}
        self.consecutive_failures = 0
        # energy integration
        self._heat_energy = 0.0
        self._extracted_energy = 0.0
        self._last_power: float | None = None
        self._last_power_time: datetime | None = None
        # longer gaps than this are not integrated (no data, no energy)
        self._max_gap = max(3 * scan_interval, 180)

    @property
    def plan(self) -> list[RegisterBlock]:
        """Return the blocks that are read in every cycle."""
        return list(self._plan)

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
        for block in list(self._plan):
            try:
                values = await self.client.async_read(
                    block.register_type, block.start, block.count
                )
            except ThermaVRegisterError as err:
                if not err.unsupported:
                    raise
                raw[block.register_type].update(await self._probe_block(block))
                continue
            raw[block.register_type].update(
                {block.start + offset: value for offset, value in enumerate(values)}
            )
        return raw

    async def _probe_block(self, block: RegisterBlock) -> dict[int, int]:
        """Find out which addresses of a rejected block the device supports.

        Runs once per rejected block. Afterwards only the supported addresses
        are read, again grouped into contiguous blocks.
        """
        result: dict[int, int] = {}
        rejected: list[int] = []
        if block.count == 1:
            rejected.append(block.start)
        else:
            for address in range(block.start, block.start + block.count):
                try:
                    values = await self.client.async_read(
                        block.register_type, address, 1
                    )
                except ThermaVRegisterError as err:
                    if not err.unsupported:
                        raise
                    rejected.append(address)
                else:
                    result[address] = values[0]

        self.unsupported.setdefault(block.register_type, set()).update(rejected)
        index = self._plan.index(block)
        self._plan[index : index + 1] = _contiguous_blocks(
            block.register_type, sorted(result)
        )
        _LOGGER.warning(
            "The heat pump rejected %s register(s) %s; they are no longer read. "
            "Entities that depend on them stay unavailable",
            block.register_type.value,
            ", ".join(str(address) for address in rejected),
        )
        return result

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

        power = thermal_power_kw(
            values.get(profile.flow_rate_key),
            values.get(profile.outlet_temperature_key),
            values.get(profile.inlet_temperature_key),
        )
        self._integrate(power)
        return ThermaVData(
            raw=raw,
            values=values,
            thermal_power=power,
            defrosting=values.get(profile.defrost_key) is True,
            heat_energy=self._heat_energy,
            extracted_energy=self._extracted_energy,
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
