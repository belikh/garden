---
title: Build and flash ESPHome 802.11s mesh firmware
summary: Configure secrets, import modular ESPHome 2026.12 packages from belikh/garden, flash JUP-GARDEN-NODE-S3 over USB-C, and verify connectivity-loss valve shutoff.
order: 20
icon: esphome
status: draft
---

## Prepare credentials and flash over USB-C

1. Copy the example secrets template inside `firmware/` and replace every placeholder with real credentials (`secrets.yaml` is ignored by Git):

   ```sh title="Create gitignored secrets.yaml"
   cd firmware
   cp secrets.yaml.example secrets.yaml
   openssl rand -base64 32
   ```

   Paste the generated 32-byte Base64 string into `api_encryption_key`, and set a 16+ character `garden_mesh_passphrase` for IEEE 802.11s SAE authentication.

2. Validate the reference root and pit node configurations against `ESPHome 2026.12+`:

   ```sh title="Validate reference node configurations"
   uvx esphome config pump-root-example.yaml
   uvx esphome config pit-node-example.yaml
   ```

   Each command prints `INFO Configuration is valid!` when validation succeeds.

3. Connect `J12` USB-C on `jup-garden-node-s3` before conformal coating or pit installation, and flash the initial `16 MB` partition table (`partitions.csv`) and firmware image:

   ```sh title="Compile and flash over USB-C JTAG"
   uvx esphome run pit-node-example.yaml
   ```

   Once flashed, insert the silicone USB-C dust plug into `J12`. Subsequent updates run over OTA across the `802.11s` mesh.

::graphic rule/end

## Modular package architecture

Site repositories can import these packages directly over Git (`url: https://github.com/belikh/garden`) without copying files:

| Package | Hardware block | Key behaviour |
| --- | --- | --- |
| `board_jup_garden_node_s3.yaml` | `ESP32-S3-WROOM-1U-N16R8` | `16 MB` Flash (`partitions.csv`), `8 MB` Octal PSRAM (`80 MHz`), `CONFIG_APP_NO_BLOBS=y`, `GPIO8` `12 to 48 V` bus telemetry, `GPIO3` `5 V` buck telemetry, die temperature |
| `mesh_80211s.yaml` | `openmac_wifi` (`mode: MESH`) | Encrypted `802.11s` mesh (`SAE`, `AMPE`, `HWMP`), `mesh_connected` binary sensor, `on_mesh_disconnected` emergency valve shutoff, `reboot_timeout: 0s` |
| `valves_and_hydraulics.yaml` | `J3`, `GPIO5`, `J9`, `J10` | `GPIO4`/`GPIO15` solenoids (`ALWAYS_OFF`), `GPIO5` `1 kHz` charge-pump PWM interlock, `5 s` API loss shutoff, max-runtime cutoff, `GPIO14` Hall flow, `GPIO1` pressure |
| `soil_dual_tdt.yaml` | `J7` (`GPIO6`, `GPIO2`, `GPIO7`) | Dual `ESP32-S3` `PCNT` channels (`internal_filter: 0us`) for `75 mm` top and `190 mm` bottom `100 MHz / 64` waveguides, NTC compensation, wetting-front cutoff, inverted-gradient leak alert |
| `wled_and_locator.yaml` | `J8` Pin 3, `J4..J6`, `GPIO21` | `GPIO46` 2-pixel upward top-cap pit-locator strobe (`3 min` auto-off button + red leak pulse) on always-on `+5V_SYS`, plus 3 WLED/E1.31 garden strips (`rmt_symbols: 48` each) and `GPIO21` `< 15 uA` buck shutdown |
| `mmwave_cap_radar.yaml` | `J8` (`HLK-LD2410B/C`) | In-ground `38°` upward-tilted `256000` baud UART radar inside `toro-traversable-cap` with Gate 0 (`0 to 0.75 m`) mower blanking |
| `mmwave_cap_ld2450.yaml` | `J8` (`HLK-LD2450`) | Optional in-ground `38°` upward-tilted 3-target 2D X/Y radar inside `toro-traversable-cap` (`46 mm` cradle) with native polygon zones |
| `expansion_gpio.yaml` | `J9`, `J10`, `J11` | `I2C` (`GPIO12/13`), two debounced garden buttons (`GPIO9/10`), and seven `J11` digital inputs/outputs (`GPIO38..42`, `GPIO47`, `GPIO48`) |

::graphic rule/end

## Zero-trust valve shutoff verification

Before burying a pit node, run two bench checks on `J3` with a `12 VDC` solenoid or test lamp:

1. **Mesh or Home Assistant disconnect shutoff:** Open `valve_1` from Home Assistant, then drop the mesh root or stop the Home Assistant API connection. Within `0 to 5 s` (`0 s` on mesh peer drop, `5 s` on TCP API loss), `emergency_valve_shutoff` sets `GPIO5` (`1 kHz` charge pump) to `0%`, turns off `GPIO4` and `GPIO15`, and publishes `OFF`. Reconnect the mesh and confirm `valve_1` remains `OFF` until Home Assistant explicitly commands it open.
2. **RMT memory budget:** Keep `rmt_symbols: 48` on all four `esp32_rmt_led_strip` outputs (`cap_locator_beacon` plus `wled_ch1..3`). `ESP32-S3` provides `192` TX RMT symbols (`4 x 48`), so the default `192` symbols per strip would exhaust RMT TX memory after the first strip.

:::see-also
- [[concepts/hardware-architecture|Hardware architecture and RF physics]]
- [[reference/pinout-and-connectors|Pinout, WAGO blocks, and BOM]]
- [[guides/jlcpcb-and-assembly|Build JLCPCB files and print the Toro pit kit]]
- [[guides/home-assistant-control|Configure Home Assistant hydraulic and moisture control]]
:::
