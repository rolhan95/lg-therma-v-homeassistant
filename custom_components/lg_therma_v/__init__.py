"""LG Therma V (Modbus): reads an LG Therma V heat pump via Modbus."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .client import ConnectionSettings, ThermaVClient
from .const import (
    CONF_BAUDRATE,
    CONF_CONNECTION_TYPE,
    CONF_PROFILE,
    CONF_SCAN_INTERVAL,
    CONF_SERIAL_PORT,
    CONF_SLAVE_ID,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import ThermaVConfigEntry, ThermaVCoordinator
from .profiles import PROFILES
from .services import async_setup_services

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the integration: register the services."""
    async_setup_services(hass)
    return True


def connection_settings(data: dict) -> ConnectionSettings:
    """Build the connection settings from config entry data or flow input."""
    return ConnectionSettings(
        connection_type=data[CONF_CONNECTION_TYPE],
        slave_id=int(data[CONF_SLAVE_ID]),
        host=data.get(CONF_HOST),
        port=int(data[CONF_PORT]) if data.get(CONF_PORT) is not None else None,
        serial_port=data.get(CONF_SERIAL_PORT),
        baudrate=(
            int(data[CONF_BAUDRATE]) if data.get(CONF_BAUDRATE) is not None else None
        ),
    )


async def async_setup_entry(hass: HomeAssistant, entry: ThermaVConfigEntry) -> bool:
    """Set up a heat pump from a config entry."""
    profile = PROFILES.get(entry.data[CONF_PROFILE])
    if profile is None:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unknown_profile",
            translation_placeholders={"profile": str(entry.data[CONF_PROFILE])},
        )

    client = ThermaVClient(connection_settings(dict(entry.data)))
    coordinator = ThermaVCoordinator(
        hass,
        entry,
        client,
        profile,
        int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
    )
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.async_close()
        raise

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ThermaVConfigEntry) -> bool:
    """Unload a config entry and close the connection."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.async_close()
    return unloaded
