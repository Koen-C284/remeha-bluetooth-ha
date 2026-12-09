# Remeha Bluetooth (unofficial)

> Community project. Not made, endorsed or supported by Remeha / BDR Thermea.
> "Remeha" is used only to say which heat pumps this works with.

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=martijnvwezel&repository=remeha-bluetooth-ha&category=integration)

Read your Remeha heat pump (Confida, Elga Ace, Eria, R290 ...) in Home Assistant
through the Bluetooth module (`EHC-07`, `EHC-16`, ...) that is already in the heat pump.
No cloud, no account, no extra hardware. You only need the **6-digit PIN** on the
sticker of the Bluetooth module.

You get: **what it is doing right now** (heating, hot water, standby, defrost ...), **COP** (now and average since installation), outdoor / flow / return / hot water temperatures, water pressure,
**electrical power** + **heat output** right now (kW), and **electricity used** + **heat delivered**
(kWh, works in the Energy dashboard). Want more? Switch to **Advanced** and tick from ~55 datapoints.

<img src="docs/sensors.png" width="320" alt="Heat pump sensors in Home Assistant">

## Install (5 minutes)

1. Home Assistant must be **close to the heat pump** and have Bluetooth
   (built-in Bluetooth or a USB Bluetooth stick on the Home Assistant machine).
2. Get the integration:
   - **Home Assistant 2026.11 or newer**: Settings → **Marketplace** → *Add from link* →
     `https://github.com/martijnvwezel/remeha-bluetooth-ha` → *Add* (connect GitHub when asked),
     then open **Remeha Bluetooth** → *Install*.
   - **Older versions**: install [HACS](https://hacs.xyz), click the **Open in HACS** button above
     (or HACS → ⋮ → *Custom repositories* → the link above, type *Integration*), then *Download*.
3. Restart Home Assistant.
4. Settings → Devices & services. Your heat pump shows up under **Discovered**
   (named `EHC-07_...`, `EHC-16_...`, etc.). Click **Add**.
5. Type the PIN from the sticker → **Submit**. Wait up to a minute. Done:
   a device **Heat pump** with sensors like `sensor.heat_pump_cop`.

New versions show up under Settings → Updates.

Manual install? Copy the folder `custom_components/remeha_bluetooth` into
`/config/custom_components/` and restart.

## Track the heat pump in the Energy dashboard

See exactly how much electricity the heat pump uses, next to your other devices:

1. Settings → Dashboards → **Energy** (or open the Energy dashboard → ⋮ → *Energy settings*).
2. Under **Individual devices** click **Add device**.
3. Pick **Heat pump Electricity used total** → *Save*.

Bars appear from the next full hour. Want the split between heating and hot water?
Also add **Electricity used heating** and **Electricity used hot water**, and set
*Upstream device* of both to **Electricity used total**, so nothing is counted twice.

The heat delivered sensors show how much heat you got for that electricity:
heat delivered ÷ electricity used = your average COP (also shown as *Average COP (SPF)*).

## Simple, Tuner or Advanced

Settings → Devices & services → **Remeha Bluetooth** → ⚙️ (Configure) → **Level**:

- **Simple** (default): the standard set above. Enough for most people.
- **Tuner**: Simple plus status and error info (hot water active, 3-way valve, season,
  blocking / locking / warning code) and the selected **weekly time programs** for heating
  and hot water (read only; state = today's switch points, attributes = every day).
- **Advanced**: starts with the Tuner set ticked. Tick or untick any datapoint for your
  controller (compressor frequency and current, defrosting, pump speed, water flow, room
  temperature, refrigerant temperatures, operating hours and starts, backup energy ...).

**Reset to default selection** (same screen) puts the ticked datapoints and settings back to
the defaults of the chosen level. It only changes which entities Home Assistant shows;
nothing is written to the heat pump.

<img src="docs/options-mode.png" width="320" alt="Choose the level"> <img src="docs/options-advanced.png" width="320" alt="Advanced: tick the datapoints you want">

## Controls (experimental)

Off by default: nothing is ever written to your heat pump unless you switch it on.
Settings → Devices & services → **Remeha Bluetooth** → ⚙️ → tick **Allow writing settings**.
Which controls you get depends on the level:

| Level | Control | Code | Object | Type / scale | Range |
|---|---|---|---|---|---|
| Simple | Zone mode (schedule / manual / frost protection / temporary) | CP320 | `0x341F:1` | enum | – |
| Simple | Manual room setpoint | CP200 | `0x3413:1` | U16, 0.1 °C | 5–30 °C |
| Simple | Temporary room setpoint | CP510 | `0x3451:1` | U16, 0.1 °C | 5–30 °C |
| Simple | Hot water comfort / eco setpoint | DP070 / DP080 | `0x3654:1` / `0x3655:1` | U16, 0.01 °C | 40–65 / 10–60 °C |
| Simple | Hot water on/off (switch) | AP017 | `0x3013` | on/off | – |
| Simple | Silent mode on/off (switch, on = level 1) | HP058 | `0x233A` | enum | – |
| Tuner | Hot water mode (schedule / manual / off) | DP200 | `0x3661:1` | enum | – |
| Tuner | Hot water ECO (heat pump only) / Comfort (+ backup) | DP051 | `0x3634` | enum | – |
| Tuner | Selected time program heating / hot water | CP570 / DP060 | `0x3458:1` / `0x3653:1` | enum | 1–3 |
| Tuner | Silent mode level | HP058 | `0x233A` | enum | off, 1, 2 |
| Tuner | Silent mode start / end (time) | HP094 / HP095 | `0x235E` / `0x235F` | 10-minute steps | 00:00–23:50 |
| Tuner | Summer/winter threshold | AP073 | `0x303A` | U16, 0.01 °C | 10–30.5 °C |
| Tuner | Forced summer mode (switch) | AP074 | `0x303B` | on/off | – |
| Tuner (config) | Heating curve slope / base point | CP230 / CP210 | `0x3416:1` / `0x3414:1` | U8 0.1 / U16 0.1 °C | 0.1–4.0 / 15–90 °C |
| Tuner (config) | Hot water hysteresis | DP120 | `0x3659:1` | U16, 0.01 °C | 2–40 °C |
| Tuner (config) | Max hot water run time / min heating time between runs | DP047 / DP048 | `0x3630` / `0x3631` | U8, hours | 1–10 / 0–10 h |
| Tuner (config) | Bivalent temperature | HP000 | `0x2300` | I16, 0.01 °C | −10–20 °C |
| Tuner (config) | Neutral band summer/winter | AP075 | `0x303C` | U16, 0.01 °C | 0–20 °C |

In **Advanced** you can also tick any of ~230 more writable settings that the heat pump
itself lists in its menu (EHC-16 only; each with the device's own min / max / step; named
`CODE name` in Dutch, as in the Remeha app). Installer settings behind the extra level-5
authorization are not offered yet.

**Weekly time programs**: service `remeha_bluetooth.set_time_program` writes one or more
days of heating or hot water program 1–3 (up to 6 switch points per day, ascending, 10-minute
steps, types eco / comfort / away / morning / evening / custom), then reads them back:

```yaml
action: remeha_bluetooth.set_time_program
data:
  kind: heating          # or hot_water
  program: 1
  days: [monday, tuesday, wednesday, thursday, friday]
  switch_points:
    - {time: "06:30", type: comfort}
    - {time: "22:00", type: eco}
```

Each change does read → write → read back over Bluetooth. The heat pump refuses values
outside its own limits (the control then shows an error), but it accepts any valid
value, so double-check before you change the heating curve or installer settings. Tested on
an EHC-16 (Confida): every control above and a time-program day accepted a write of its
current value. Zone parameters use the first zone (CIRCA). Protocol details: write op
`0x04` (values over 4 bytes in segments, like `GetList`), reply `0x05` = accepted, `0x06` +
SDO abort = refused (thanks to
[mcc-tweakers/esphome-remeha-confida](https://github.com/mcc-tweakers/esphome-remeha-confida)).

## Nederlands, kort

Zet Home Assistant (met Bluetooth) in de buurt van de warmtepomp, installeer deze
integratie via *Instellingen → Marketplace → Toevoegen via link* (of HACS op oudere versies), herstart, en klik bij *Instellingen → Apparaten & diensten*
op **Toevoegen** bij `EHC-07_...` / `EHC-16_...`. Vul de 6-cijferige pincode van de sticker in. Klaar.

Stroomverbruik volgen: *Energie-instellingen → Individuele apparaten → Apparaat toevoegen*
→ kies **Heat pump Electricity used total**.

Meer zien? *Remeha Bluetooth → ⚙️ Configureren → Niveau*: **Tuner** (status, foutcodes,
klokprogramma's) of **Geavanceerd** (zelf aanvinken). *Instellingen laten schrijven* voegt
instellingen toe (setpunten, warm water, stille modus, stooklijn ...). *Terug naar
standaardselectie* zet alleen de aangevinkte lijst terug; er wordt niets naar de warmtepomp geschreven.

## Problems

| Message | What to do |
|---|---|
| *No module found* | Home Assistant is too far away, or Bluetooth is off. |
| *Module refused this PIN* | Check the sticker; wait 1 minute (module locks after a wrong PIN). |
| *Could not connect* | Close the Remeha app on phones nearby (only one connection at a time). |

Only one device can be connected to the module at a time: while Home Assistant is
connected, the Remeha app can't connect.

## Status

**Status** shows what the heat pump is doing (the AM012 code from the Remeha app):
*Heating*, *Hot water*, *Heat demand*, *Standby*, *Pump post-run*, *Frost protection* ...
**Sub status** (diagnostic) gives the detail, e.g. *Normal internal setpoint* or *Defrost with HP*.
Handy for automations, like "notify when it starts making hot water".

## How it works

See [`spec_folder/SPEC.md`](spec_folder/SPEC.md). In short: BLE bonding with the PIN,
two fixed challenge/response handshakes, then reads every 30 s. On `EHC-16` the core
values come from the `0x501D` monitoring block (one read, offsets verified live); on
other controllers from batched `GetList` (`0x08`) reads of standard CANopen objects.

## Tested on

| Heat pump | Controller | Status |
|---|---|---|
| Remeha Confida | `EHC-16` | ✅ verified live (monitoring block + counters + Advanced datapoints); all controls, the ~230 menu settings (read) and time programs (read + write of the current value) |
| Remeha Elga Ace | `EHC-07` | ✅ verified live (`GetList` path); controls not tested yet ([#7](https://github.com/martijnvwezel/remeha-bluetooth-ha/issues/7)) |
| Other `EHC-*` / `CU-*` (Elga Ace `EHC-12`/`EHC-15`, Mercuria Ace, Eria Tower, Calenta/Tzerra Ace ...) | | ❔ should work (same CANopen objects), not tested yet |

Got another model? Please open an issue with your controller name (shown on the device
page) and whether the values match the heat pump display.

## Development

```
pip install -r requirements_test.txt
pytest                        # flow + sensor + protocol tests with a fake gateway
python3 tools/try_client.py   # talk to a real module from a Linux laptop
```

**Releases are automatic:** bump `version` in `custom_components/remeha_bluetooth/manifest.json`
in your PR. After it is merged to `main`, GitHub Actions runs the tests and publishes release
`v<version>` (with release notes from the merged PRs). Merges without a version bump release nothing.

## Support

[!["Buy Me A Coffee"](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://www.buymeacoffee.com/muino)

MIT licensed. Not affiliated with Remeha / BDR Thermea.
