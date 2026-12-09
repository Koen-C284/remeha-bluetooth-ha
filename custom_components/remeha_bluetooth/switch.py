"""Writable on/off settings (hot water, silent mode, forced summer). Only with 'Allow writing' on."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RemehaConfigEntry
from .client import WriteError
from .controls import Control
from .entity import RemehaEntity, control_name


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RemehaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        RemehaSwitch(coordinator, c) for c in coordinator.controls if c.platform == "switch"
    )


class RemehaSwitch(RemehaEntity, SwitchEntity):
    def __init__(self, coordinator, control: Control) -> None:
        super().__init__(coordinator, SwitchEntityDescription(
            key=control.key, translation_key=None if control.generated else control.key,
            entity_category=EntityCategory.CONFIG if control.config else None,
        ))
        self._control = control
        control_name(self, control)

    @property
    def is_on(self) -> bool | None:
        v = self._value
        return bool(v) if isinstance(v, int) and not isinstance(v, bool) else None

    async def _set(self, on: bool) -> None:
        try:
            await self.coordinator.async_write(self._control, on)
        except (WriteError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
