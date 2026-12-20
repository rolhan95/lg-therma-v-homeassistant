"""Config flow, reconfigure flow and options flow."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import selector
import voluptuous as vol

from . import connection_settings
from .client import (
    ThermaVClient,
    ThermaVConnectionError,
    ThermaVNoResponseError,
    ThermaVRegisterError,
)
from .const import (
    CONF_BAUDRATE,
    CONF_CONNECTION_TYPE,
    CONF_POWER_SENSOR,
    CONF_PROFILE,
    CONF_SCAN_INTERVAL,
    CONF_SERIAL_PORT,
    CONF_SLAVE_ID,
    CONNECTION_SERIAL,
    CONNECTION_TCP,
    CONNECTION_TYPES,
    DEFAULT_BAUDRATE,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE_ID,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MAX_SLAVE_ID,
    MIN_SCAN_INTERVAL,
    MIN_SLAVE_ID,
)
from .coordinator import ThermaVConfigEntry
from .profiles import DEFAULT_PROFILE, PROFILES

ENTRY_TITLE = "LG Therma V"
BAUDRATES = ["2400", "4800", "9600", "19200", "38400"]

_SCAN_INTERVAL_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=MIN_SCAN_INTERVAL,
        max=MAX_SCAN_INTERVAL,
        step=1,
        unit_of_measurement="s",
        mode=selector.NumberSelectorMode.BOX,
    )
)


async def async_test_connection(data: dict[str, Any]) -> str | None:
    """Read the test register of the profile. Return an error key or None."""
    profile = PROFILES[data[CONF_PROFILE]]
    client = ThermaVClient(connection_settings(data))
    try:
        await client.async_read(
            profile.connection_test.register_type, profile.connection_test.address
        )
    except ThermaVNoResponseError:
        return "no_response"
    except ThermaVConnectionError:
        return "cannot_connect"
    except ThermaVRegisterError as err:
        # "Illegal address/function" means the register map does not fit.
        # Every other Modbus exception (for example a gateway reporting that
        # the target did not respond) means the heat pump did not answer.
        return "invalid_response" if err.unsupported else "no_response"
    finally:
        await client.async_close()
    return None


class ThermaVConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a heat pump: general settings first, then the connection."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._data: dict[str, Any] = {}
        self._scan_interval = DEFAULT_SCAN_INTERVAL

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ThermaVConfigEntry) -> ThermaVOptionsFlow:
        """Return the options flow."""
        return ThermaVOptionsFlow()

    @property
    def _reconfiguring(self) -> bool:
        return self.source == SOURCE_RECONFIGURE

    def _defaults(self) -> dict[str, Any]:
        """Return the values the forms are prefilled with."""
        if self._reconfiguring:
            return {**self._get_reconfigure_entry().data, **self._data}
        return self._data

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the connection of an existing entry."""
        return await self.async_step_user(user_input)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for connection type, slave ID, profile and poll interval."""
        if user_input is not None:
            self._data = {
                CONF_CONNECTION_TYPE: user_input[CONF_CONNECTION_TYPE],
                CONF_SLAVE_ID: int(user_input[CONF_SLAVE_ID]),
                CONF_PROFILE: user_input[CONF_PROFILE],
            }
            if CONF_SCAN_INTERVAL in user_input:
                self._scan_interval = int(user_input[CONF_SCAN_INTERVAL])
            if user_input[CONF_CONNECTION_TYPE] == CONNECTION_SERIAL:
                return await self.async_step_serial()
            return await self.async_step_network()

        defaults = self._defaults()
        schema: dict[Any, Any] = {
            vol.Required(
                CONF_CONNECTION_TYPE,
                default=defaults.get(CONF_CONNECTION_TYPE, CONNECTION_TCP),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=list(CONNECTION_TYPES),
                    translation_key="connection_type",
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Required(
                CONF_SLAVE_ID, default=defaults.get(CONF_SLAVE_ID, DEFAULT_SLAVE_ID)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_SLAVE_ID,
                    max=MAX_SLAVE_ID,
                    step=1,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_PROFILE, default=defaults.get(CONF_PROFILE, DEFAULT_PROFILE)
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(value=profile_id, label=profile.name)
                        for profile_id, profile in PROFILES.items()
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        }
        if not self._reconfiguring:
            schema[vol.Required(CONF_SCAN_INTERVAL, default=self._scan_interval)] = (
                _SCAN_INTERVAL_SELECTOR
            )
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema))

    async def async_step_network(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for host and port of the RS-485 gateway."""
        errors: dict[str, str] = {}
        defaults = self._defaults()
        if user_input is not None:
            defaults = {**defaults, **user_input}
            data = {
                **self._data,
                CONF_HOST: user_input[CONF_HOST].strip(),
                CONF_PORT: int(user_input[CONF_PORT]),
            }
            result = await self._async_finish(data, errors)
            if result is not None:
                return result

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)
                ): selector.TextSelector(),
                vol.Required(
                    CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1, max=65535, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="network", data_schema=schema, errors=errors
        )

    async def async_step_serial(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the serial port of a USB RS-485 adapter."""
        errors: dict[str, str] = {}
        defaults = self._defaults()
        if user_input is not None:
            defaults = {**defaults, **user_input}
            data = {
                **self._data,
                CONF_SERIAL_PORT: user_input[CONF_SERIAL_PORT].strip(),
                CONF_BAUDRATE: int(user_input[CONF_BAUDRATE]),
            }
            result = await self._async_finish(data, errors)
            if result is not None:
                return result

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SERIAL_PORT,
                    default=defaults.get(CONF_SERIAL_PORT, vol.UNDEFINED),
                ): selector.TextSelector(),
                vol.Required(
                    CONF_BAUDRATE,
                    default=str(defaults.get(CONF_BAUDRATE, DEFAULT_BAUDRATE)),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=BAUDRATES, mode=selector.SelectSelectorMode.DROPDOWN
                    )
                ),
            }
        )
        return self.async_show_form(step_id="serial", data_schema=schema, errors=errors)

    def _already_configured(self, data: dict[str, Any]) -> bool:
        """Return True if another entry uses the same endpoint and slave ID."""
        keys = (
            (CONF_SERIAL_PORT, CONF_SLAVE_ID)
            if data[CONF_CONNECTION_TYPE] == CONNECTION_SERIAL
            else (CONF_HOST, CONF_PORT, CONF_SLAVE_ID)
        )
        own_id = self._get_reconfigure_entry().entry_id if self._reconfiguring else None
        return any(
            entry.entry_id != own_id
            and all(entry.data.get(key) == data[key] for key in keys)
            for entry in self._async_current_entries()
        )

    async def _async_finish(
        self, data: dict[str, Any], errors: dict[str, str]
    ) -> ConfigFlowResult | None:
        """Test the connection and create or update the entry.

        Returns None if the form has to be shown again; ``errors`` then says why.
        """
        if self._already_configured(data):
            return self.async_abort(reason="already_configured")

        if error := await async_test_connection(data):
            errors["base"] = error
            return None

        if self._reconfiguring:
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data=data
            )
        return self.async_create_entry(
            title=ENTRY_TITLE,
            data=data,
            options={CONF_SCAN_INTERVAL: self._scan_interval},
        )


class ThermaVOptionsFlow(OptionsFlowWithReload):
    """Options: poll interval and the electrical power sensor for the COP."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the options."""
        if user_input is not None:
            options: dict[str, Any] = {
                CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL])
            }
            if user_input.get(CONF_POWER_SENSOR):
                options[CONF_POWER_SENSOR] = user_input[CONF_POWER_SENSOR]
            return self.async_create_entry(data=options)

        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): _SCAN_INTERVAL_SELECTOR,
                vol.Optional(
                    CONF_POWER_SENSOR,
                    description={"suggested_value": options.get(CONF_POWER_SENSOR)},
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", device_class="power")
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
