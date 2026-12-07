# 01 · Hardware setup

## Boards

| | ESP32 DevKit V1 | ESP32-S3 Super Mini |
|---|---|---|
| SoC | ESP32-D0WD (Xtensa LX6, 2 cores, 240 MHz) | ESP32-S3FH4R2 (Xtensa LX7, 2 cores, 240 MHz) |
| USB | USB-UART bridge (CP2102 or CH340) | native USB (Serial/JTAG on GPIO19/20) |
| Windows driver | [CP210x](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers) or CH340 (WCH) | built in |
| PlatformIO board | `esp32dev` | `esp32-s3-devkitc-1` + 4 MB flash override |
| BOOT button | GPIO0 | GPIO0 |

Find the port in **Device Manager → Ports (COM & LPT)**. The DevKit shows as "Silicon Labs CP210x" or
"USB-SERIAL CH340"; the S3 shows as "USB Serial Device" / "USB JTAG/serial debug unit".

### Flashing tips

- **DevKit:** if upload stops at `Connecting....`, hold **BOOT**, tap **EN**, release BOOT.
- **S3 Super Mini (first flash):** hold **BOOT**, plug in USB (or tap **RST**), release BOOT, then upload.
  Afterwards the firmware's USB-CDC port lets PlatformIO reset it automatically.
- Use a data-capable USB cable, connected directly (not through a hub) for timing runs.

## TFT display

### 1. Identify the controller

| Module you have | Controller | `[display]` entry in `firmware/platformio.ini` |
|---|---|---|
| 1.3" / 1.54" square, 240×240 | ST7789 | `tft_st7789_240x240` |
| 1.14" 135×240 | ST7789 | `tft_st7789_135x240` |
| 2.0" 240×320 (no SD slot) | ST7789 | `tft_st7789_240x320` (default) |
| 2.2" / 2.4" / 2.8" 240×320, often with SD slot (**ours**) | ILI9341 | `tft_ili9341_240x320` (current) |
| 1.8" 128×160, red PCB | ST7735 | `tft_st7735_128x160` |

Change the one line in `[display]`:

```ini
[display]
build_flags = ${tft_ili9341_240x320.build_flags}
```

### Our module: 2.4" "TFT SPI 240X320 V1.3" (red PCB)

ILI9341 controller, XPT2046 touch (U1) and a microSD slot on the same board. The project uses only the
display. **J1 is open** on this board, so the onboard regulator (U2) is in circuit: power **VCC from 5 V**
(DevKit `VIN`, S3 Super Mini `5V`). The logic pins are 3.3 V and connect directly. `LED` drives the backlight
through transistor Q1, so a GPIO can switch it. Leave all `T_*` (touch), `SDO(MISO)` and `SD_*` pins
unconnected. `[display]` is already set to `tft_ili9341_240x320`.

| Module pin (left → right) | ESP32 DevKit V1 pin (silkscreen) | ESP32-S3 Super Mini |
|---|---|---|
| VCC | **VIN** (5 V from USB) | **5V** |
| GND | GND | GND |
| CS | D5 (GPIO5) | GPIO10 |
| RESET | TX2 (GPIO17) | GPIO8 |
| DC | RX2 (GPIO16) | GPIO9 |
| SDI(MOSI) | D23 (GPIO23) | GPIO11 |
| SCK | D18 (GPIO18) | GPIO12 |
| LED | D4 (GPIO4) | GPIO7 |
| SDO(MISO), T_CLK, T_CS, T_DIN, T_DO, T_IRQ | not connected | not connected |

### 2. Wiring (generic modules)

Module pins are named differently by vendors: **SCL/SCK/CLK**, **SDA/MOSI/DIN**, **RES/RST**,
**DC/RS/A0**, **BLK/BL/LED**.

| TFT pin | ESP32 DevKit V1 | ESP32-S3 Super Mini |
|---|---|---|
| VCC | 3V3 | 3V3 |
| GND | GND | GND |
| SCL / SCK | GPIO18 | GPIO12 |
| SDA / MOSI | GPIO23 | GPIO11 |
| RES / RST | GPIO17 | GPIO8 |
| DC | GPIO16 | GPIO9 |
| CS | GPIO5 | GPIO10 |
| BL / BLK / LED | GPIO4 | GPIO7 |
| MISO / SDO | not connected | not connected |

Pins are set per board in `firmware/platformio.ini` (`[esp32_base]`, `[s3_base]`). Notes:

- Most modules run at 3.3 V. Some ILI9341 boards have a regulator and a **J1** jumper: with J1 open feed
  5 V to VCC (logic stays 3.3 V).
- 7-pin ST7789 modules have **no CS pin**: set `-DTFT_CS=-1 -DTFT_SPI_MODE=SPI_MODE3` in your board section.
- GPIO5 (DevKit) is a strapping pin; it is fine as CS because the TFT does not pull it low at reset.
- Do not use GPIO19/20 on the S3 (USB) or GPIO6–11 on the DevKit (internal flash).

### 3. Check it

Flash `esp32_m1_nofee` (or `s3_m1_nofee`). The screen should show a blue header `MODEL 1 POLICY` with the board name,
the shortened key address, the chain id, max value and allowlist size, then `Waiting for host...`.

| Symptom | Fix |
|---|---|
| Backlight off, nothing visible | BL wiring; some modules need BL to 3V3 directly |
| White or black screen, backlight on | wrong controller entry, or DC/CS swapped |
| Colours inverted | add `-DTFT_INVERSION_ON=1` (or `_OFF=1`) to your `[tft_...]` entry |
| Red and blue swapped | add `-DTFT_RGB_ORDER=TFT_BGR` |
| Image shifted / noise strip | wrong resolution entry (e.g. 240×240 vs 240×320) |
| S3 crashes in `tft.init()` | `-DUSE_HSPI_PORT=1` is already set; also try lowering `SPI_FREQUENCY` |

## Approval build (stretch)

`esp32_m1_approval` / `s3_m1_approval` show permitted transfers on the TFT and wait 30 s for the **BOOT** button.
No extra hardware is needed. To add a dedicated reject button, wire it from a free GPIO to GND and set
`-DPIN_REJECT=<gpio>` in the board section.

## Photos

Add photos of the final wiring for both boards here (`docs/img/`), with the module's markings visible.
