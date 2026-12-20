"""Services of the LG Therma V (Modbus) integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
import voluptuous as vol

from .client import ThermaVError
from .const import (
    ATTR_ADDRESS,
    ATTR_CONFIG_ENTRY_ID,
    ATTR_COUNT,
    ATTR_REGISTER_TYPE,
    DOMAIN,
    MAX_READ_COUNT,
    SERVICE_READ_REGISTER,
)
from .coordinator import ThermaVConfigEntry
from .profiles import RegisterType

READ_REGISTER_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_REGISTER_TYPE): vol.In([t.value for t in RegisterType]),
        vol.Required(ATTR_ADDRESS): vol.All(vol.Coerce(int), vol.Range(0, 65535)),
        vol.Optional(ATTR_COUNT, default=1): vol.All(
            vol.Coerce(int), vol.Range(1, MAX_READ_COUNT)
        ),
    }
)


def _resolve_entry(hass: HomeAssistant, entry_id: str | None) -> ThermaVConfigEntry:
    """Return the loaded config entry the service call is meant for."""
    entries: list[ThermaVConfigEntry] = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if entry_id is not None:
        for entry in entries:
            if entry.entry_id == entry_id:
                return entry
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="entry_not_loaded"
        )
    if len(entries) == 1:
        return entries[0]
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="entry_required" if entries else "entry_not_loaded",
    )


async def _async_read_register(call: ServiceCall) -> ServiceResponse:
    """Read registers directly from the heat pump (for testing addresses).

    Only one call per heat pump runs at a time. A second call is refused
    instead of being queued, so service calls can never pile up in front
    of the regular polling or of a write.
    """
    entry = _resolve_entry(call.hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    register_type = RegisterType(call.data[ATTR_REGISTER_TYPE])
    address: int = call.data[ATTR_ADDRESS]
    count: int = call.data[ATTR_COUNT]
    coordinator = entry.runtime_data
    if coordinator.service_read_active:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="read_busy"
        )
    coordinator.service_read_active = True
    try:
        values = await coordinator.client.async_read(register_type, address, count)
    except ThermaVError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="read_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    finally:
        coordinator.service_read_active = False
    signed = [value - 0x10000 if value >= 0x8000 else value for value in values]
    response: dict = {
        ATTR_REGISTER_TYPE: register_type.value,
        ATTR_ADDRESS: address,
        ATTR_COUNT: count,
        "values": values,
    }
    if register_type in (RegisterType.INPUT, RegisterType.HOLDING):
        response["values_signed"] = signed
    return response


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the services.

    ``read_register`` reads any address of the heat pump, so it is only
    open to administrators (and to automations and scripts).
    """
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_READ_REGISTER,
        _async_read_register,
        schema=READ_REGISTER_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
