"""Write frame, write-response parsing, and the number/select control entities."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.remeha_bluetooth import protocol as P
from custom_components.remeha_bluetooth.client import RemehaData, RemehaSession, WriteError
from custom_components.remeha_bluetooth.const import DOMAIN
from custom_components.remeha_bluetooth.controls import CONTROLS_BY_KEY

ADDR = "00:80:E1:11:22:33"


# ---- protocol ---------------------------------------------------------------
def test_build_write_matches_mcc_example():
    # AP058 0x302B:0 = 0.8 bar (U8, gain 0.1 -> raw 0x08), docs/readme.md §5.2
    assert P.build_write(0x302B, 0, b"\x08").hex(" ") == "ff 01 02 00 00 00 04 00 01 30 2b 00 08 b7 94"


def test_build_write_cp200_live_frame():
    # CP200 0x3413:1 = 23.0 °C (U16, gain 0.1 -> 230), accepted live on an EHC-16
    assert (P.build_write(0x3413, 1, (230).to_bytes(2, "little")).hex(" ")
            == "ff 01 02 00 00 00 04 00 01 34 13 01 e6 00 6f 56")


def test_build_write_rejects_bad_value():
    with pytest.raises(ValueError):
        P.build_write(0x3413, 1, b"")


def test_parse_write_ok_and_abort():
    ok = P.parse_write_response(bytes.fromhex("0102000000050001341301"))
    assert ok is not None and ok.ok and (ok.index, ok.sub) == (0x3413, 1)
    body = bytes.fromhex("0102000000060001341301") + (0x06090031).to_bytes(4, "little")
    err = P.parse_write_response(body)
    assert err is not None and not err.ok and err.abort_code == 0x06090031
    assert err.reason == "abort 0x06090031 value too high"
    # a read response is not a write response
    assert P.parse_write_response(bytes.fromhex("0102000000010001341301e600")) is None


def test_reassembler_accepts_live_write_reply():
    asm = P.Reassembler()
    body = asm.feed(bytes.fromhex("ff0102000000050001341301452f"))  # captured live
    assert body is not None
    r = P.parse_write_response(body)
    assert r is not None and r.ok


# ---- encoding ---------------------------------------------------------------
def test_control_encode():
    assert CONTROLS_BY_KEY["set_manual_room_setpoint"].encode(23) == b"\xe6\x00"
    assert CONTROLS_BY_KEY["set_dhw_comfort_setpoint"].encode(55) == (5500).to_bytes(2, "little")
    assert CONTROLS_BY_KEY["set_heating_curve_slope"].encode(0.9) == b"\x09"
    assert CONTROLS_BY_KEY["set_zone_mode"].encode("manual") == b"\x01"
    with pytest.raises(ValueError):
        CONTROLS_BY_KEY["set_manual_room_setpoint"].encode(40)
    with pytest.raises(ValueError):
        CONTROLS_BY_KEY["set_zone_mode"].encode("bogus")


# ---- session.write against a fake gateway ------------------------------------
class WriteGateway:
    """Answers reads with the stored value and writes with 0x05 (or 0x06 abort)."""

    def __init__(self, store: dict, refuse: int | None = None):
        self.cbs = {}
        self.store = store
        self.refuse = refuse
        self.writes: list[bytes] = []

    async def start_notify(self, uuid, cb):
        self.cbs[uuid] = cb

    async def write_gatt_char(self, uuid, data: bytes, response=True):
        from custom_components.remeha_bluetooth import client as C
        body = data[1:-2]
        key = (int.from_bytes(body[8:10], "big"), body[10])
        if body[5] == P.OP_READ_REQ:
            out = body[:5] + bytes([P.OP_READ_RESP]) + body[6:11] + self.store[key]
        else:
            self.writes.append(bytes(data))
            if self.refuse is None:
                self.store[key] = bytes(body[11:])
                out = body[:5] + bytes([P.OP_WRITE_RESP]) + body[6:11]
            else:
                out = body[:5] + bytes([P.OP_WRITE_ERROR]) + body[6:11] + self.refuse.to_bytes(4, "little")
        for pkt in P.segment_frame(P.wrap_frame(bytes(out))):
            self.cbs[C.RSP](None, bytearray(pkt))


async def test_session_write_reads_back():
    gw = WriteGateway({(0x3413, 1): b"\xc8\x00"})
    s = RemehaSession(gw)
    from custom_components.remeha_bluetooth import client as C
    await gw.start_notify(C.RSP, lambda _c, d: s._rsp.put_nowait(bytes(d)))
    back = await s.write(0x3413, 1, b"\xe6\x00")
    assert back == b"\xe6\x00"
    assert gw.writes[0].hex(" ") == "ff 01 02 00 00 00 04 00 01 34 13 01 e6 00 6f 56"


async def test_session_write_skips_unchanged():
    gw = WriteGateway({(0x3413, 1): b"\xc8\x00"})
    s = RemehaSession(gw)
    from custom_components.remeha_bluetooth import client as C
    await gw.start_notify(C.RSP, lambda _c, d: s._rsp.put_nowait(bytes(d)))
    back = await s.write(0x3413, 1, b"\xc8\x00")
    assert back == b"\xc8\x00"
    assert gw.writes == []


async def test_session_write_refused():
    gw = WriteGateway({(0x3413, 1): b"\xc8\x00"}, refuse=0x06090031)
    s = RemehaSession(gw)
    from custom_components.remeha_bluetooth import client as C
    await gw.start_notify(C.RSP, lambda _c, d: s._rsp.put_nowait(bytes(d)))
    with pytest.raises(WriteError, match="value too high"):
        await s.write(0x3413, 1, b"\xff\x00")


# ---- HA entities ------------------------------------------------------------
VALUES = {"cop": 4.1, "status_code": 3, "substatus_code": 30,
          "set_manual_room_setpoint": 20.0, "set_zone_mode": "manual",
          "set_heating_curve_slope": 0.9}


def _session():
    client = MagicMock(); client.disconnect = AsyncMock(); client.is_connected = True
    s = MagicMock(); s.device_model = "EHC-16"
    s.read_all = AsyncMock(return_value=RemehaData(dict(VALUES)))
    s.write = AsyncMock(side_effect=lambda idx, sub, raw: raw)
    return client, s


async def _setup(hass, allow_write: bool):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=ADDR, title="Heat pump",
                            data={"address": ADDR, "pin": "123456", "model": "EHC-16"},
                            options={"mode": "simple", "allow_write": allow_write})
    entry.add_to_hass(hass)
    client, s = _session()
    p = patch("custom_components.remeha_bluetooth.coordinator.async_open_session",
              AsyncMock(return_value=(client, s)))
    p.start()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry, s, p


async def test_no_controls_without_allow_write(hass):
    _entry, s, p = await _setup(hass, allow_write=False)
    try:
        assert hass.states.async_all("number") == []
        assert hass.states.async_all("select") == []
        keys = {e.key for e in s.read_all.call_args.args[0]}
        assert not any(k.startswith("set_") for k in keys)
    finally:
        p.stop()


async def test_number_and_select_write(hass):
    _entry, s, p = await _setup(hass, allow_write=True)
    try:
        st = hass.states.get("number.heat_pump_manual_room_setpoint_cp200")
        assert st is not None and float(st.state) == 20.0
        assert hass.states.get("select.heat_pump_zone_mode_cp320").state == "manual"

        await hass.services.async_call("number", "set_value", {
            "entity_id": "number.heat_pump_manual_room_setpoint_cp200", "value": 23},
            blocking=True)
        s.write.assert_awaited_with(0x3413, 1, b"\xe6\x00")

        await hass.services.async_call("select", "select_option", {
            "entity_id": "select.heat_pump_zone_mode_cp320", "option": "scheduling"},
            blocking=True)
        s.write.assert_awaited_with(0x341F, 1, b"\x00")

        s.write.side_effect = WriteError("Write 0x3413:1 refused: abort 0x06090031 value too high")
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call("number", "set_value", {
                "entity_id": "number.heat_pump_manual_room_setpoint_cp200", "value": 25},
                blocking=True)
    finally:
        p.stop()
