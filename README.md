# Hardware — Embedded Workbench for Hermes Agent

![Hardware Plugin Banner](docs/banner.png)

A cross-platform embedded hardware workbench plugin for **Hermes Agent** (macOS, Linux, and Windows), derived from [omarchy-hardware](https://github.com/sergiudanstan/omarchy-hardware).

Gives Hermes Agent safe, deterministic tools for working with **Arduino, ESP32, Raspberry Pi Pico / RP2040, STM32 Nucleo, and Raspberry Pi** boards:

- **USB Board Discovery (`hw_list_boards`)** — Enumerates connected USB serial development boards by VID/PID, returning port, friendly name, FQBN, default baud rate, and matched pinout profile.
- **Manufacturer-Documented Pinout Profiles (`hw_board_profile`)** — Bundled strict TOML profiles for Arduino Uno R3, Nano, Mega 2560, ESP32-DevKitC, Raspberry Pi Pico, Pico W, STM32 Nucleo-64 F401RE/F411RE/F446RE, and Raspberry Pi 40-pin header (logic voltage, 5V tolerance, per-pin current limits, reserved flash/USB pins, caution/strapping pins).
- **Deterministic Wiring Safety Validator (`hw_check_wiring`)** — Checks proposed circuit connections against the board profile and flags 5V-on-3.3V damage risks, reserved pins, strapping pins, duplicate assignments, I2C pull-up issues, and load current limits.
- **34-Part I2C Peripheral Identifier (`hw_identify_i2c`)** — Matches discovered 7-bit I2C addresses and chip-ID register readings (BME/BMP280, MPU-6050/9250, SSD1306, ADS1115, VL53L0X, PCF8574, etc.) against a bundled catalog. Includes a read-only I2C probe sketch in `templates/hw_probe/hw_probe.ino`.
- **Bounded Serial I/O (`hw_serial_read`, `hw_serial_write`)** — Read-only bounded serial log capture (max 30s, max 64 KB) and confirm-gated serial writes (`confirm=true` required).
- **Safe Firmware Build & Flash (`hw_compile_sketch`, `hw_upload_sketch`)** — Wraps `arduino-cli` with `shell=False` and a minimal environment; uploading firmware always requires explicit `confirm=true`.
- **Environment Diagnostics (`hw_lab_report`, `/hardware`, `hermes hardware`)** — Redacted lab summary of connected boards, `arduino-cli` availability, and bundled data catalogs.
- **Bundled Workflow Skill (`hardware-workbench`)** — Guides the agent to inspect pin profiles, validate wiring, compile first, and ask before flashing or writing serial.

## Install

From the Hermes Plugin Catalog:

```bash
hermes plugins install hardware
```

Or directly from GitHub:

```bash
hermes plugins install https://github.com/sergiudanstan/hermes-hardware
```

## Optional Requirements

- **Serial port access (Linux):** Add your user to `uucp` (Arch/Omarchy) or `dialout` (Debian/Ubuntu) and log back in.
- **Compiling & flashing:** Install [`arduino-cli`](https://arduino.github.io/arduino-cli/) separately and install your target board core (e.g. `arduino:avr`, `esp32:esp32`, `rp2040:rp2040`). Board discovery, pinout profiles, wiring checks, I2C identification, and serial I/O work without `arduino-cli`.

## CLI & Chat Commands

- In chat: `/hardware` (status summary) or `/hardware profiles` (list bundled board profiles)
- In terminal:
  - `hermes hardware boards [--all] [--json]`
  - `hermes hardware profiles [--json]`
  - `hermes hardware report [--json]`

## Disclosure

- **Local serial ports:** `hw_list_boards` enumerates USB serial ports via `pyserial`. `hw_serial_read` opens the specified connected serial port read-only with bounded duration (<= 30s) and byte cap (<= 64 KB). `hw_serial_write` writes up to 4 KB to a connected serial port only when `confirm=true`.
- **Subprocess execution:** `hw_compile_sketch` and `hw_upload_sketch` invoke `arduino-cli` directly (`shell=False`) with a minimal environment and a 180s timeout. `hw_upload_sketch` requires `confirm=true`.
- **Network & credentials:** Makes no network calls, reads no credential stores or `.env` files, spawns no background daemons, and performs no self-updates.

## License

MIT — Copyright (c) 2026 Sergiu-Dan Stan. Derived from [omarchy-hardware](https://github.com/sergiudanstan/omarchy-hardware).
