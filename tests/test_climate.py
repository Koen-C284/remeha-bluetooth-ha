"""Thermostat (climate entity, zone CIRCA): gating, values, writes, cooling detection."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.remeha_bluetooth.client import RemehaData
from custom_components.remeha_bluetooth.const import DOMAIN

ADDR = "00:80:E1:11:22:33"
ENT = "climate.heat_pump_thermostat"
# Live EHC-16: no room sensor (CM030 = 0x8000 -> None), manual 21.0, cooling off (AP028 = 0)
BASE = {"status_code": 3, "substatus_code": 30, "room_temperature": None,
        "room_setpoint": 21.0, "zone_mode": "manual", "cooling_config": "off",
        "set_forced_cooling": 0}


async def _setup(hass, values, mode="simple", allow_write=True):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=ADDR, title="Heat pump",
                            data={"address": ADDR, "pin": "123456", "model": "EHC-16"},
                            options={"mode": mode, "allow_write": allow_write})
    entry.add_to_hass(hass)
    client = MagicMock(); client.disconnect = AsyncMock(); client.is_connected = True
    s = MagicMock(); s.device_model = "EHC-16"
    s.read_all = AsyncMock(return_value=RemehaData(dict(values)))
    s.write = AsyncMock(side_effect=lambda idx, sub, raw: raw)
    s.read = AsyncMock(return_value=None)  # time programs (Tuner and up): not needed here
    p = patch("custom_components.remeha_bluetooth.coordinator.async_open_session",
              AsyncMock(return_value=(client, s)))
    p.start()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return s, p


async def test_no_thermostat_without_allow_write(hass):
    s, p = await _setup(hass, BASE, allow_write=False)
    try:
        assert hass.states.async_all("climate") == []
        keys = {e.key for e in s.read_all.call_args.args[0]}
        assert "cooling_config" not in keys
    finally:
        p.stop()


@pytest.mark.parametrize("mode", ["simple", "tuner", "advanced"])
async def test_thermostat_on_every_level(hass, mode):
    s, p = await _setup(hass, BASE, mode=mode)
    try:
        st = hass.states.get(ENT)
        assert st is not None and st.state == "heat"
        keys = [e.key for e in s.read_all.call_args.args[0]]
        assert {"room_temperature", "room_setpoint", "zone_mode", "cooling_config"} <= set(keys)
        assert len(keys) == len(set(keys))  # no double reads
    finally:
        p.stop()


async def test_heat_only_state(hass):
    s, p = await _setup(hass, BASE)
    try:
        st = hass.states.get(ENT)
        assert st.attributes["hvac_modes"] == ["heat"]
        assert st.attributes["current_temperature"] is None
        assert st.attributes["temperature"] == 21.0
        assert st.attributes["preset_mode"] == "manual"
        assert st.attributes["hvac_action"] == "heating"
        assert (st.attributes["min_temp"], st.attributes["max_temp"]) == (5, 30)
        # a cooling status without cooling configured is not shown as cooling
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call("climate", "set_hvac_mode", {
                "entity_id": ENT, "hvac_mode": "cool"}, blocking=True)
        s.write.assert_not_awaited()
    finally:
        p.stop()


async def test_target_manual_writes_cp200(hass):
    s, p = await _setup(hass, BASE)
    try:
        await hass.services.async_call("climate", "set_temperature", {
            "entity_id": ENT, "temperature": 21.5}, blocking=True)
        s.write.assert_awaited_once_with(0x3413, 1, (215).to_bytes(2, "little"))
    finally:
        p.stop()


@pytest.mark.parametrize("zone_mode", ["scheduling", "temporary"])
async def test_target_schedule_writes_cp510_only(hass, zone_mode):
    s, p = await _setup(hass, {**BASE, "zone_mode": zone_mode})
    try:
        await hass.services.async_call("climate", "set_temperature", {
            "entity_id": ENT, "temperature": 19}, blocking=True)
        s.write.assert_awaited_once_with(0x3451, 1, (190).to_bytes(2, "little"))
    finally:
        p.stop()


async def test_target_refused_in_antifrost_and_out_of_range(hass):
    s, p = await _setup(hass, {**BASE, "zone_mode": "antifrost"})
    try:
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call("climate", "set_temperature", {
                "entity_id": ENT, "temperature": 20}, blocking=True)
        s.write.assert_not_awaited()
    finally:
        p.stop()


async def test_presets(hass):
    s, p = await _setup(hass, {**BASE, "zone_mode": "temporary"})
    try:
        st = hass.states.get(ENT)
        assert st.attributes["preset_mode"] == "temporary"
        assert st.attributes["preset_modes"] == ["scheduling", "manual", "antifrost", "temporary"]
        await hass.services.async_call("climate", "set_preset_mode", {
            "entity_id": ENT, "preset_mode": "scheduling"}, blocking=True)
        s.write.assert_awaited_once_with(0x341F, 1, b"\x00")
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call("climate", "set_preset_mode", {
                "entity_id": ENT, "preset_mode": "temporary"}, blocking=True)
        assert s.write.await_count == 1
    finally:
        p.stop()


async def test_write_error_surfaces(hass):
    s, p = await _setup(hass, BASE)
    try:
        from custom_components.remeha_bluetooth.client import WriteError
        s.write.side_effect = WriteError("refused")
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call("climate", "set_temperature", {
                "entity_id": ENT, "temperature": 22}, blocking=True)
    finally:
        p.stop()


async def test_cooling_available(hass):
    s, p = await _setup(hass, {**BASE, "cooling_config": "active", "status_code": 7})
    try:
        st = hass.states.get(ENT)
        assert st.attributes["hvac_modes"] == ["heat_cool", "cool"]
        assert st.state == "heat_cool"
        assert st.attributes["hvac_action"] == "cooling"
        await hass.services.async_call("climate", "set_hvac_mode", {
            "entity_id": ENT, "hvac_mode": "cool"}, blocking=True)
        s.write.assert_awaited_once_with(0x3011, 0, b"\x01")
    finally:
        p.stop()


async def test_forced_cooling_target_writes_cp140(hass):
    s, p = await _setup(hass, {**BASE, "cooling_config": "free", "set_forced_cooling": 1})
    try:
        assert hass.states.get(ENT).state == "cool"
        await hass.services.async_call("climate", "set_temperature", {
            "entity_id": ENT, "temperature": 24}, blocking=True)
        s.write.assert_awaited_once_with(0x3412, 1, (240).to_bytes(2, "little"))
        await hass.services.async_call("climate", "set_hvac_mode", {
            "entity_id": ENT, "hvac_mode": "heat_cool"}, blocking=True)
        s.write.assert_awaited_with(0x3011, 0, b"\x00")
    finally:
        p.stop()
