"""Hermes tool registrations and handlers for embedded hardware development."""

from __future__ import annotations

import json
import platform
from typing import Any

from . import board_profiles, boards, errors, flash, peripherals, serial_io, wiring
from .errors import ToolError

TOOLSET = "hardware"
EMOJI = "\U0001f50c"  # electric plug


def _json_reply(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=False)


def _run_tool(fn, *args, **kwargs) -> str:
    try:
        return _json_reply(errors.ok(**fn(*args, **kwargs)))
    except ToolError as exc:
        return _json_reply(exc.as_result())
    except Exception as exc:
        return _json_reply(ToolError(errors.SERIAL_ERROR, str(exc)).as_result())


def hw_list_boards(args: dict[str, Any] | None = None, **_: Any) -> str:
    args = args or {}
    include_unknown = bool(args.get("include_unknown", False))
    return _run_tool(lambda: {"boards": boards.list_boards(include_unknown=include_unknown)})


def hw_board_profile(args: dict[str, Any] | None = None, **_: Any) -> str:
    args = args or {}
    profile_id = str(args.get("profile_id") or "").strip()
    fqbn = str(args.get("fqbn") or "").strip()
    port = str(args.get("port") or "").strip()

    def _lookup() -> dict[str, Any]:
        if not profile_id and not fqbn and not port:
            return {"profiles": board_profiles.index()}
        target_id = profile_id
        if not target_id and port:
            found = boards.find_board_by_port(port)
            if found is None:
                raise ToolError(
                    errors.PORT_NOT_FOUND,
                    f"No connected board found on port {port!r}.",
                    "Run hw_list_boards to see connected ports.",
                )
            target_id = str(found.get("profile_id") or "")
            if not target_id:
                raise board_profiles.not_found(found.get("fqbn") or port)
        if not target_id and fqbn:
            target_id = board_profiles.profile_id_for_fqbn(fqbn) or ""
            if not target_id:
                raise board_profiles.not_found(fqbn)
        return {"profile": board_profiles.export(target_id)}

    return _run_tool(_lookup)


def hw_check_wiring(args: dict[str, Any] | None = None, **_: Any) -> str:
    args = args or {}
    profile_id = str(args.get("profile_id") or "").strip()
    connections = args.get("connections")

    def _check() -> dict[str, Any]:
        if not profile_id:
            raise ToolError(
                errors.INVALID_ARGUMENT,
                "profile_id is required.",
                "Call hw_board_profile with no arguments to list available profile IDs.",
            )
        profile = board_profiles.export(profile_id)
        return wiring.check(profile, connections)

    return _run_tool(_check)


def hw_identify_i2c(args: dict[str, Any] | None = None, **_: Any) -> str:
    args = args or {}
    devices = args.get("devices")

    def _identify() -> dict[str, Any]:
        if devices is None:
            return {"catalog_size": len(peripherals.table()), "id_registers": {
                k: sorted(v) for k, v in peripherals.id_reads().items()
            }}
        return {"matches": peripherals.identify(devices)}

    return _run_tool(_identify)


def hw_serial_read(args: dict[str, Any] | None = None, **_: Any) -> str:
    args = args or {}
    return _run_tool(
        serial_io.read_serial,
        port=str(args.get("port") or ""),
        baud=args.get("baud"),
        duration_sec=args.get("duration_sec", 2.0),
        max_bytes=args.get("max_bytes", 16_384),
    )


def hw_serial_write(args: dict[str, Any] | None = None, **_: Any) -> str:
    args = args or {}
    return _run_tool(
        serial_io.write_serial,
        port=str(args.get("port") or ""),
        data=args.get("data", ""),
        baud=args.get("baud"),
        confirm=args.get("confirm") is True,
        append_newline=bool(args.get("append_newline", True)),
        wait_reply_sec=args.get("wait_reply_sec", 1.0),
        max_bytes=args.get("max_bytes", 8_192),
    )


def hw_compile_sketch(args: dict[str, Any] | None = None, **_: Any) -> str:
    args = args or {}
    return _run_tool(
        flash.compile_sketch,
        sketch_path=str(args.get("sketch_path") or ""),
        fqbn=str(args.get("fqbn") or ""),
    )


def hw_upload_sketch(args: dict[str, Any] | None = None, **_: Any) -> str:
    args = args or {}
    return _run_tool(
        flash.upload_sketch,
        sketch_path=str(args.get("sketch_path") or ""),
        fqbn=str(args.get("fqbn") or ""),
        port=str(args.get("port") or ""),
        confirm=args.get("confirm") is True,
        compile_first=bool(args.get("compile_first", True)),
    )


def hw_lab_report(args: dict[str, Any] | None = None, **_: Any) -> str:
    def _report() -> dict[str, Any]:
        detected: list[dict[str, Any]] = []
        serial_error: str | None = None
        try:
            detected = boards.list_boards(include_unknown=False)
        except ToolError as exc:
            serial_error = exc.message
        cli_path = flash.find_arduino_cli()
        return {
            "platform": platform.system().lower(),
            "architecture": platform.machine(),
            "connected_boards": detected,
            "serial_error": serial_error,
            "arduino_cli_available": cli_path is not None,
            "board_profiles_count": len(board_profiles.index()),
            "i2c_catalog_count": len(peripherals.table()),
        }

    return _run_tool(_report)


_TOOL_SPECS: list[tuple[str, Any, str, dict[str, Any], list[str]]] = [
    (
        "hw_list_boards",
        hw_list_boards,
        "List connected USB development boards (Arduino, ESP32, Raspberry Pi Pico/RP2040, STM32 Nucleo, etc.) with port, VID/PID, FQBN, and matched pinout profile.",
        {
            "include_unknown": {
                "type": "boolean",
                "description": "Include unrecognised serial ports (default false).",
            }
        },
        [],
    ),
    (
        "hw_board_profile",
        hw_board_profile,
        "Return manufacturer-documented pinout, logic voltage, 5V tolerance, per-pin current limits, reserved pins, and caution/strapping pins for a board. Call with no arguments to list all available profiles.",
        {
            "profile_id": {"type": "string", "description": "Profile ID (e.g. 'arduino_uno_r3', 'esp32_devkitc', 'raspberry_pi_pico')."},
            "fqbn": {"type": "string", "description": "Arduino FQBN to match against a profile."},
            "port": {"type": "string", "description": "Connected serial port path to resolve to its board profile."},
        },
        [],
    ),
    (
        "hw_check_wiring",
        hw_check_wiring,
        "Deterministically validate a proposed circuit wiring plan against a board's electrical profile (checks 3.3V/5V logic mismatch, reserved flash/USB pins, strapping pins, duplicate assignments, I2C pull-ups, and load current limits).",
        {
            "profile_id": {"type": "string", "description": "Board profile ID (from hw_board_profile)."},
            "connections": {
                "type": "array",
                "description": "List of wire connections, each with pin, part, role, and optional part_voltage, load, i2c_address, pull_up, current_ma.",
                "items": {"type": "object"},
            },
        },
        ["profile_id", "connections"],
    ),
    (
        "hw_identify_i2c",
        hw_identify_i2c,
        "Identify I2C sensors, displays, and peripherals from bus addresses and optional chip-ID register readings against the built-in 34-part catalog.",
        {
            "devices": {
                "type": "array",
                "description": "List of discovered I2C devices, e.g. [{'address': '0x76', 'id': {'0xd0': '0x60'}}]. Omit to list catalog metadata.",
                "items": {"type": "object"},
            }
        },
        [],
    ),
    (
        "hw_serial_read",
        hw_serial_read,
        "Read bounded serial output from a connected development board (read-only).",
        {
            "port": {"type": "string", "description": "Serial device path from hw_list_boards."},
            "baud": {"type": "integer", "description": "Baud rate (defaults to the board's default baud)."},
            "duration_sec": {"type": "number", "description": "Capture duration in seconds (0.1 to 30, default 2.0)."},
            "max_bytes": {"type": "integer", "description": "Maximum bytes to read (1 to 65536, default 16384)."},
        },
        ["port"],
    ),
    (
        "hw_serial_write",
        hw_serial_write,
        "Send a bounded UTF-8 command/payload to a connected board over serial and optionally capture its reply. Requires confirm=true after user approval.",
        {
            "port": {"type": "string", "description": "Serial device path from hw_list_boards."},
            "data": {"type": "string", "description": "UTF-8 text to write to the board."},
            "baud": {"type": "integer", "description": "Baud rate (defaults to the board's default baud)."},
            "confirm": {"type": "boolean", "description": "Must be true after the user explicitly approves writing to the board."},
            "append_newline": {"type": "boolean", "description": "Append '\\n' if not already present (default true)."},
            "wait_reply_sec": {"type": "number", "description": "Seconds to listen for a reply after writing (0 to 30, default 1.0)."},
            "max_bytes": {"type": "integer", "description": "Maximum reply bytes to capture (default 8192)."},
        },
        ["port", "data", "confirm"],
    ),
    (
        "hw_compile_sketch",
        hw_compile_sketch,
        "Compile an Arduino/ESP32/RP2040/STM32 sketch using arduino-cli without flashing.",
        {
            "sketch_path": {"type": "string", "description": "Path to the sketch directory or .ino file."},
            "fqbn": {"type": "string", "description": "Fully Qualified Board Name (e.g. 'arduino:avr:uno', 'esp32:esp32:esp32')."},
        },
        ["sketch_path", "fqbn"],
    ),
    (
        "hw_upload_sketch",
        hw_upload_sketch,
        "Compile and upload firmware to a connected board via arduino-cli. Requires confirm=true after explicit user approval.",
        {
            "sketch_path": {"type": "string", "description": "Path to the sketch directory or .ino file."},
            "fqbn": {"type": "string", "description": "Fully Qualified Board Name."},
            "port": {"type": "string", "description": "Serial device path from hw_list_boards."},
            "confirm": {"type": "boolean", "description": "Must be true after the user explicitly approves flashing the board."},
            "compile_first": {"type": "boolean", "description": "Compile before uploading (default true)."},
        },
        ["sketch_path", "fqbn", "port", "confirm"],
    ),
    (
        "hw_lab_report",
        hw_lab_report,
        "Return a local hardware environment summary (may include device identifiers): connected boards, arduino-cli availability, and bundled profile/I2C catalog counts.",
        {},
        [],
    ),
]


TOOL_NAMES: list[str] = [spec[0] for spec in _TOOL_SPECS]


def register_tools(ctx) -> None:
    """Register all hardware tools into the Hermes tool registry."""
    for name, handler, description, properties, required in _TOOL_SPECS:
        parameters: dict[str, Any] = {"type": "object", "properties": properties}
        if required:
            parameters["required"] = required
        ctx.register_tool(
            name=name,
            toolset=TOOLSET,
            handler=handler,
            description=description,
            schema={"name": name, "description": description, "parameters": parameters},
            emoji=EMOJI,
        )
