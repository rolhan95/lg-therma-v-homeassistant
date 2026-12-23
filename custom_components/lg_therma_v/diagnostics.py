"""Diagnostics: raw dump of all registers that were read."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import CONF_SERIAL_PORT
from .coordinator import ThermaVConfigEntry
from .profiles import RegisterType

TO_REDACT = {CONF_HOST, CONF_SERIAL_PORT}


def _signed(value: int) -> int:
    return value - 0x10000 if value >= 0x8000 else value


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ThermaVConfigEntry
) -> dict[str, Any]:
    """Return the diagnostics of a config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data
    profile = coordinator.profile

    names: dict[tuple[RegisterType, int], str] = {
        (definition.register_type, definition.address): definition.key
        for definition in (*profile.sensors, *profile.binary_sensors)
    }

    registers: dict[str, list[dict[str, Any]]] = {}
    for register_type in RegisterType:
        rows: list[dict[str, Any]] = []
        for address, raw in sorted(data.raw.get(register_type, {}).items()):
            row: dict[str, Any] = {"address": address, "raw": raw}
            if register_type in (RegisterType.INPUT, RegisterType.HOLDING):
                row["raw_signed"] = _signed(raw)
                row["raw_hex"] = f"0x{raw:04X}"
            key = names.get((register_type, address))
            if key is not None:
                row["key"] = key
                row["value"] = data.values.get(key)
            rows.append(row)
        registers[register_type.value] = rows

    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "profile": {"id": profile.profile_id, "name": profile.name},
        "write": {
            "writable": sorted(
                f"{register_type.value} {address}"
                for register_type, address in coordinator.client.writable
            ),
            "setpoint_interval_minutes": (
                coordinator.write_settings.setpoint_interval.total_seconds() / 60
            ),
            "setpoint_min_change": coordinator.write_settings.setpoint_min_change,
        },
        "poll": {
            "blocks": [
                {
                    "type": block.register_type.value,
                    "start": block.start,
                    "count": block.count,
                }
                for block in coordinator.plan
            ],
            "unsupported": {
                register_type.value: sorted(addresses)
                for register_type, addresses in coordinator.unsupported.items()
            },
            "rejected": {
                register_type.value: sorted(addresses)
                for register_type, addresses in coordinator.rejected.items()
            },
            "last_update_success": coordinator.last_update_success,
            "consecutive_failures": coordinator.consecutive_failures,
            "update_interval_seconds": (
                coordinator.update_interval.total_seconds()
                if coordinator.update_interval
                else None
            ),
        },
        "calculated": {
            "flow_source": coordinator.flow_source,
            "flow_rate_l_min": data.flow_rate,
            "thermal_power_kw": data.thermal_power,
            "defrosting": data.defrosting,
            "heat_energy_kwh_since_start": data.heat_energy,
            "extracted_energy_kwh_since_start": data.extracted_energy,
        },
        "registers": registers,
    }
