"""Remeha heat pump via the built-in Bluetooth module (EHC-07/12/15/16, CU-*)."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .catalog import (
    BY_KEY,
    LEGIONELLA_OVERDUE_KEY,
    SETPOINT_CODES,
    TIME_PROGRAMS,
    WEEKDAYS,
    encode_time_program_day,
)
from .client import WriteError
from .controls import CONTROLS_BY_KEY
from .menu_controls import MENU_CONTROLS_BY_KEY
from .const import CONF_MODEL, DOMAIN, THERMOSTAT_KEY
from .coordinator import RemehaCoordinator
from .pairing import async_remove_bond

PLATFORMS = [
    Platform.BINARY_SENSOR, Platform.CLIMATE, Platform.NUMBER, Platform.SELECT, Platform.SENSOR,
    Platform.SWITCH, Platform.TIME,
]

type RemehaConfigEntry = ConfigEntry[RemehaCoordinator]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

READ_SCHEMA = vol.Schema(
    {
        vol.Required("index"): vol.Any(cv.positive_int, cv.string),
        vol.Optional("sub", default=0): cv.positive_int,
        vol.Optional("element", default=1): cv.positive_int,
    }
)


SLOT_SCHEMA = vol.Schema({
    vol.Required("time"): cv.string,
    vol.Required("type"): vol.In(list(SETPOINT_CODES)),
})
TIME_PROGRAM_SCHEMA = vol.Schema({
    vol.Required("kind"): vol.In(["heating", "hot_water"]),
    vol.Required("program"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
    vol.Required("days"): vol.All(cv.ensure_list, [vol.In(list(WEEKDAYS))]),
    vol.Required("switch_points"): vol.All(cv.ensure_list, [SLOT_SCHEMA], vol.Length(max=6)),
})
_KIND = {"heating": "ch_time_program", "hot_water": "dhw_time_program"}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the read_object (diagnostics) and set_time_program services."""

    async def set_time_program(call: ServiceCall) -> None:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise HomeAssistantError("No Remeha Bluetooth device set up")
        coordinator = entries[0].runtime_data
        slots = [(p["time"], p["type"]) for p in call.data["switch_points"]]
        try:
            encode_time_program_day(slots)  # validate before touching the heat pump
            for day in call.data["days"]:
                await coordinator.async_write_time_program(
                    _KIND[call.data["kind"]], call.data["program"], day, slots)
        except (ValueError, WriteError) as err:
            raise HomeAssistantError(str(err)) from err

    hass.services.async_register(
        DOMAIN, "set_time_program", set_time_program, schema=TIME_PROGRAM_SCHEMA,
    )

    async def read_object(call: ServiceCall) -> ServiceResponse:
        index = call.data["index"]
        index = int(index, 0) if isinstance(index, str) else index
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise HomeAssistantError("No Remeha Bluetooth device set up")
        resp = await entries[0].runtime_data.async_read_detail(
            index, call.data["sub"], call.data["element"]
        )
        if resp is None:
            raise HomeAssistantError("No answer from the gateway")
        data = resp.data
        out: ServiceResponse = {
            "hex": data.hex(),
            "sdo_abort": f"0x{resp.abort_code:08X}" if resp.is_abort and resp.abort_code is not None else None,
            "int16": [
                int.from_bytes(data[i:i + 2], "little", signed=True)
                for i in range(0, len(data) - 1, 2)
            ],
        }
        if not resp.is_abort and len(data) == 4:
            out["uint32"] = int.from_bytes(data, "little")
        return out

    hass.services.async_register(
        DOMAIN, "read_object", read_object, schema=READ_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RemehaConfigEntry) -> bool:
    coordinator = RemehaCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    if coordinator.model_code and entry.data.get(CONF_MODEL) != coordinator.model_code:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_MODEL: coordinator.model_code}
        )
    _remove_unused_entities(
        hass, entry,
        {e.key for e in coordinator.extras} | {c.key for c in coordinator.controls}
        | set(coordinator.time_programs) | ({THERMOSTAT_KEY} if coordinator.climate else set())
        | ({LEGIONELLA_OVERDUE_KEY} if coordinator.legionella_overdue else set()),
    )
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _remove_unused_entities(hass: HomeAssistant, entry: ConfigEntry, active: set[str]) -> None:
    """Drop optional entities the user switched off, so no 'unavailable' leftovers."""
    registry = er.async_get(hass)
    prefix = f"{entry.data[CONF_ADDRESS]}_"
    for ent in er.async_entries_for_config_entry(registry, entry.entry_id):
        key = ent.unique_id.removeprefix(prefix)
        known = (key in BY_KEY or key in CONTROLS_BY_KEY or key in MENU_CONTROLS_BY_KEY
                 or key in TIME_PROGRAMS or key in (THERMOSTAT_KEY, LEGIONELLA_OVERDUE_KEY))
        if known and key not in active:
            registry.async_remove(ent.entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: RemehaConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await entry.runtime_data.async_shutdown()
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Forget the Bluetooth bond so a new setup starts clean."""
    try:
        await async_remove_bond(entry.data[CONF_ADDRESS])
    except Exception:  # noqa: BLE001
        pass
