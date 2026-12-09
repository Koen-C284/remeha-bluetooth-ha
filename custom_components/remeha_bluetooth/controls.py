"""Writable settings (number / select), only active when the user allows writing.

No Home Assistant imports. Indices from the Remeha parameter codebook
(github.com/mcc-tweakers/esphome-remeha-confida, data/Remeha_parametercodeboek.xlsx).
Zone parameters are arrays: zone CIRCA is subindex 1 (also for the DHW zone DP070/DP080),
node 1. All indices below were read live on an EHC-16 (sub 2+ -> abort 0x06090011).
Write: op 0x04 -> 0x05 accepted / 0x06 + SDO abort (see protocol.build_write).
"""

from __future__ import annotations

from dataclasses import dataclass

from .catalog import Extra

_SIZE = {"u8": 1, "u16": 2, "enum": 1}


@dataclass(frozen=True)
class Control:
    key: str
    name: str
    name_nl: str
    code: str
    index: int
    sub: int
    vtype: str            # u8 | u16 | enum
    scale: float = 1      # raw = value * scale
    unit: str | None = None
    min: float = 0
    max: float = 0
    step: float = 1
    options: dict[int, str] | None = None  # enum: raw -> option key
    config: bool = False  # entity_category config

    @property
    def platform(self) -> str:
        return "select" if self.vtype == "enum" else "number"

    def as_extra(self) -> Extra:
        """Read descriptor, so the coordinator reads the current value with the sensors."""
        return Extra(
            self.key, self.name, self.name_nl, self.code, self.index, self.sub,
            self.vtype, self.scale, self.unit, None, None, enum_map=self.options,
        )

    def encode(self, value: float | str) -> bytes:
        """Value (number or option key) -> raw little-endian bytes for the write."""
        if self.vtype == "enum":
            assert self.options is not None
            raw = next((k for k, v in self.options.items() if v == value), None)
            if raw is None:
                raise ValueError(f"{self.key}: unknown option {value!r}")
        else:
            v = float(value)
            if not self.min <= v <= self.max:
                raise ValueError(f"{self.key}: {v} outside {self.min}..{self.max}")
            raw = round(v * self.scale)
        return int(raw).to_bytes(_SIZE[self.vtype], "little")


ZONE_MODE = {0: "scheduling", 1: "manual", 2: "antifrost", 3: "temporary"}

CONTROLS: tuple[Control, ...] = (
    Control("set_zone_mode", "Zone mode", "Zonemodus", "CP320",
            0x341F, 1, "enum", options=ZONE_MODE),
    Control("set_manual_room_setpoint", "Manual room setpoint", "Handmatige kamertemperatuur",
            "CP200", 0x3413, 1, "u16", 10, "°C", 5, 30, 0.5),
    Control("set_temporary_room_setpoint", "Temporary room setpoint",
            "Tijdelijke kamertemperatuur", "CP510", 0x3451, 1, "u16", 10, "°C", 5, 30, 0.5),
    Control("set_dhw_comfort_setpoint", "Hot water comfort setpoint",
            "Warmwater comforttemperatuur", "DP070", 0x3654, 1, "u16", 100, "°C", 40, 65, 0.5),
    Control("set_dhw_eco_setpoint", "Hot water eco setpoint", "Warmwater eco-temperatuur",
            "DP080", 0x3655, 1, "u16", 100, "°C", 10, 60, 0.5),
    Control("set_heating_curve_slope", "Heating curve slope", "Stooklijn helling", "CP230",
            0x3416, 1, "u8", 10, None, 0.1, 4.0, 0.1, config=True),
    Control("set_heating_curve_base", "Heating curve base point", "Stooklijn voetpunt",
            "CP210", 0x3414, 1, "u16", 10, "°C", 15, 90, 0.5, config=True),
)

CONTROLS_BY_KEY = {c.key: c for c in CONTROLS}
