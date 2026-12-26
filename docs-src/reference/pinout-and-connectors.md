---
title: Pinout, WAGO blocks, and BOM
summary: Complete ESP32-S3 GPIO map, soldered WAGO connector assignments, and LCSC assembly parts for jup-garden-node-s3 and jup-irr-ant-24.
order: 10
icon: sliders
status: draft
---

## WAGO terminal blocks

All 11 field connectors on `jup-garden-node-s3` (`104 x 92 mm`) are through-hole soldered WAGO blocks placed outside the North (`Y = 16.5 mm`) and South (`Y = 73.2 mm`) conformal-coating mask lines (`43` poles total).

| Ref | WAGO MPN | LCSC | Poles | Signals (Pin 1 -> N) |
| --- | --- | --- | --- | --- |
| `J1` | `236-402` (5.0 mm) | `C2908682` | 2 | `+12..48V_RAW`, `GND` (2-wire garden trunk IN) |
| `J2` | `236-402` (5.0 mm) | `C2908682` | 2 | `+12..48V_RAW`, `GND` (2-wire garden trunk THRU) |
| `J3` | `2601-1103` lever | `C2908661` | 3 | `+12V`, `VALVE1_SW` (`IO4`), `VALVE2_SW` (`IO15`) |
| `J4` | `2601-1103` lever | `C2908661` | 3 | `+12V_FUSED`, `WLED1_5V_DATA` (`IO16`), `GND` |
| `J5` | `2601-1103` lever | `C2908661` | 3 | `+5V_FUSED`, `WLED2_5V_DATA` (`IO17`), `GND` |
| `J6` | `2601-1103` lever | `C2908661` | 3 | `+5V_FUSED`, `WLED3_5V_DATA` (`IO18`), `GND` |
| `J7` | `2601-1104` lever | `C2908662` | 4 | `PROBE_TOP_AC` (`IO6`), `ROD_GND`, `PROBE_BOT_AC` (`IO2`), `NTC_10K` (`IO7`) |
| `J8` | `2601-1106` lever | `C2908664` | 6 | `+5V_SYS`, `GND`, `CAP_BEACON_5V` (`IO46`), `MMWAVE_TX` (`IO43`), `MMWAVE_RX` (`IO44`), `MMWAVE_OUT` (`IO11`) |
| `J9` | `2601-1105` lever | `C2908663` | 5 | `+3V3`, `GND`, `I2C_SDA` (`IO12`), `I2C_SCL` (`IO13`), `FLOW_1WIRE` (`IO14`) |
| `J10` | `2601-1105` lever | `C2908663` | 5 | `GND`, `IO1` (`ADC1_0`), `IO9` (`TCH9`), `IO10` (`TCH10`), `+3V3` |
| `J11` | `2601-1108` lever | `C2908666` | 8 | `GND`, `IO38`, `IO39`, `IO40`, `IO41`, `IO42`, `IO47`, `IO48` |

::graphic rule/end

## ESP32-S3-WROOM-1U-N16R8 GPIO allocation

Pins `28`, `29`, and `30` (`GPIO35`, `GPIO36`, `GPIO37`) connect internally to the 8 MB Octal PSRAM inside `ESP32-S3-WROOM-1U-N16R8` and remain unconnected on the PCB.

| GPIO | Net | Direction | Function |
| --- | --- | --- | --- |
| `GPIO0` | `GPIO0_BOOT` | Input | `SW2` boot strap button |
| `GPIO1` | `IO1_ADC0` | Analogue / IO | `J10` Pin 2 (`ADC1_CH0`, water line pressure transducer) |
| `GPIO2` | `SOIL_BOT_PCNT` | Pulse In | `PCNT1` input from `U10` `74HC4060D` (`/64` of `190 mm` bottom 316L TDT probe) |
| `GPIO3` | `VLED5_ADC` | Analogue | `ADC1_CH2` `+5V_LED` buck rail telemetry |
| `GPIO4` | `VALVE1_EN` | Output | Primary `12 VDC 4.8 W` solenoid valve (`Q1` via watchdog `Q4`) |
| `GPIO5` | `VALVE_HB` | PWM Out | `1 kHz` square-wave hardware charge-pump watchdog (`D5`, `C7`, `C8`) |
| `GPIO6` | `SOIL_TOP_PCNT` | Pulse In | `PCNT0` input from `U8` `74HC4060D` (`/64` of `75 mm` top 316L TDT probe) |
| `GPIO7` | `SOIL_NTC` | Analogue | `ADC1_CH6` `10 kohm` `0.1%` divider for soil NTC thermistor (`J7` Pin 4) |
| `GPIO8` | `VBUS48_ADC` | Analogue | `ADC1_CH7` `12 to 48 VDC` input bus voltage monitor |
| `GPIO9` | `IO9_ADC_TCH` | Analogue / Touch | `J10` Pin 3 (`ADC1_CH8` / capacitive button 1) |
| `GPIO10` | `IO10_ADC_TCH` | Analogue / Touch | `J10` Pin 4 (`ADC1_CH9` / capacitive button 2) |
| `GPIO11` | `MMWAVE_OUT` | Input | `J8` Pin 6 hardware presence interrupt from `LD2410B/C` or `LD2450` |
| `GPIO12` | `I2C_SDA` | Bi-dir | `J9` Pin 3 I2C data |
| `GPIO13` | `I2C_SCL` | Output | `J9` Pin 4 I2C clock |
| `GPIO14` | `FLOW_1WIRE` | Input / Bi-dir | `J9` Pin 5 Hall pulse flow meter or Dallas 1-Wire bus |
| `GPIO15` | `VALVE2_EN` | Output | Secondary `12 VDC` solenoid or `12 V` garden spotlight (`Q2` via `Q5`) |
| `GPIO16` | `WLED1_3V3` | RMT Out | `74AHCT125` `5 V` buffered WLED Channel 1 (`J4`, `12 V` power) |
| `GPIO17` | `WLED2_3V3` | RMT Out | `74AHCT125` `5 V` buffered WLED Channel 2 (`J5`, `5 V` power) |
| `GPIO18` | `WLED3_3V3` | RMT Out | `74AHCT125` `5 V` buffered WLED Channel 3 (`J6`, `5 V` power) |
| `GPIO19` | `USB_DN` | USB | `J12` USB-C native JTAG/CDC `D-` |
| `GPIO20` | `USB_DP` | USB | `J12` USB-C native JTAG/CDC `D+` |
| `GPIO21` | `WLED_PWR_EN` | Output | Enables `U3` `LM76005` `5 V` LED buck and `Q3` `12 V` LED switch |
| `GPIO38..42` | `IO38..42_EXP` | IO | `J11` Pins 2 to 6 general digital expansion |
| `GPIO43` | `MMWAVE_TX` | UART TX | `J8` Pin 4 radar UART TX (`256000` baud) |
| `GPIO44` | `MMWAVE_RX` | UART RX | `J8` Pin 5 radar UART RX (`256000` baud) |
| `GPIO46` | `CAP_BEACON_3V3` | RMT Out | `74AHCT125` Gate 4 `5 V` buffered upward lid-locator LED strobe (`J8` Pin 3) |
| `GPIO47..48` | `IO47..48_EXP` | IO | `J11` Pins 7 to 8 general digital expansion |

::graphic rule/end

## Key active components (JLCPCB / LCSC)

| Designator | MPN | Package | LCSC | Role |
| --- | --- | --- | --- | --- |
| `U1` | `ESP32-S3-WROOM-1U-N16R8` | Module (`U.FL`) | `C2913206` | 240 MHz dual-core MCU, 16 MB Flash, 8 MB PSRAM |
| `U2`, `U3` | `LM76005RNPR` | `WQFN-30-EP` | `C507016` | `3.5 to 60 V`, `5.0 A`, `95.5%` sync buck (`12 V` and `5 V` rails) |
| `U4` | `TPS563201DDCR` | `SOT-23-6` | `C112047` | Always-on `+5V_SYS` rail for mmWave radar and `74AHCT125` |
| `U5` | `AMS1117-3.3` | `SOT-223` | `C6186` | Low-ripple `+3.3 V` RF and logic regulator |
| `U6` | `74AHCT125PW,118` | `TSSOP-14` | `C59445` | Quad `3.3 V` to `5.0 V` driver (3 WLED channels + `J8` lid locator strobe) |
| `LED1`, `LED2` (lid) | `WS2812B-B/W` | `PLCC-4 5050` | `C2761795` | Dual upward-pointing `~40 lm` RGB pit-locator strobes on `jup-irr-ant-24` |
| `FB1`, `FB2` (lid) | `BLM18AG601SN1D` | `0603` | `C1015` | `600 ohm` RF choke ferrite beads isolating `jup-irr-ant-24` beacon wires |
| `U7`, `U9` | `SN74LVC1G14DBVR` | `SOT-23-5` | `C7829` | Dual `100 MHz` Schmitt-trigger TDT soil waveguide oscillators |
| `U8`, `U10` | `74HC4060D,653` | `SOIC-16` | `C5601` | Dual `/64` ripple counter prescalers into `PCNT0` and `PCNT1` |
| `Q1`, `Q2` | `AOD4184A` | `TO-252` | `C25794` | `40 V`, `50 A` low-side solenoid / spotlight MOSFETs |
| `Q3` | `AOD403` | `TO-252` | `C15797` | `30 V`, `15 A` high-side `12 V` WLED daytime power cutoff |
| `D1` | `SMBJ58CA` | `SMB` | `C123794` | `600 W` `58 V` bidirectional trench surge TVS |
| `D5` | `BAT54S` | `SOT-23` | `C73589` | Dual Schottky diode for `1 kHz` valve watchdog charge pump |

:::see-also
- [[concepts/hardware-architecture|Hardware architecture and RF physics]]
- [[guides/jlcpcb-and-assembly|Build JLCPCB files and print the Toro pit kit]]
:::
