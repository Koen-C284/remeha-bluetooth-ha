"""Writable numeric settings (setpoints, heating curve). Only with 'Allow writing' on."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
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
        RemehaNumber(coordinator, c) for c in coordinator.controls if c.platform == "number"
    )


class RemehaNumber(RemehaEntity, NumberEntity):
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, control: Control) -> None:
        super().__init__(coordinator, NumberEntityDescription(
            key=control.key, translation_key=None if control.generated else control.key,
            native_unit_of_measurement=control.unit,
            native_min_value=control.min, native_max_value=control.max,
            native_step=control.step,
            entity_category=EntityCategory.CONFIG if control.config else None,
        ))
        self._control = control
        control_name(self, control)

    @property
    def native_value(self) -> float | None:
        v = self._value
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.async_write(self._control, value)
        except (WriteError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err
