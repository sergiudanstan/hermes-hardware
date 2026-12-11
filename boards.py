"""Cross-platform USB serial board discovery.

Enumerates connected development boards (Arduino, ESP32, RP2040/Pico, STM32
Nucleo, Teensy, micro:bit, Adafruit, etc.) across macOS, Linux, and Windows
using pyserial's list_ports and the VID/PID identification table in ids.py.
"""

from __future__ import annotations

import os
import platform
from typing import Any

from . import board_profiles, errors, ids
from .errors import ToolError


def _import_list_ports():
    try:
        from serial.tools import list_ports  # type: ignore[import-untyped]
    except ImportError as exc:
        raise ToolError(
            errors.TOOL_MISSING,
            "pyserial is not installed in the Hermes Python environment.",
            "Reinstall or validate the plugin with dependencies: hermes plugins install hardware",
        ) from exc
    return list_ports


def _hex_id(value: int | None) -> str | None:
    if value is None:
        return None
    return f"{value:04x}"


def _classify_port(port_info: Any) -> dict[str, Any]:
    device = str(getattr(port_info, "device", "") or "")
    vid = _hex_id(getattr(port_info, "vid", None))
    pid = _hex_id(getattr(port_info, "pid", None))
    product = getattr(port_info, "product", None) or None
    manufacturer = getattr(port_info, "manufacturer", None) or None
    description = getattr(port_info, "description", None) or ""
    serial_number = getattr(port_info, "serial_number", None) or None

    board: ids.BoardInfo | None = None
    if vid and pid:
        if vid == "2e8a":
            board = ids.identify_rp2_app(pid, product)
        if board is None:
            board = ids.identify(vid, pid)
        if board.board_type == "unknown_serial" and vid == "0483":
            nucleo = ids.identify_nucleo(product or description)
            if nucleo is not None:
                board = nucleo

    if board is None:
        board = ids.BoardInfo("unknown_serial", description or "Serial device", None, 115200)

    is_known = board.board_type not in ("unknown_serial", "usb_serial_bridge")
    profile_id = board_profiles.profile_id_for_fqbn(board.fqbn)

    accessible: bool | None = None
    if platform.system() != "Windows" and device.startswith("/dev/"):
        accessible = os.access(device, os.R_OK | os.W_OK)

    return {
        "port": device,
        "board_type": board.board_type,
        "name": board.friendly_name,
        "fqbn": board.fqbn,
        "default_baud": board.baud,
        "profile_id": profile_id,
        "vid": vid,
        "pid": pid,
        "manufacturer": manufacturer,
        "product": product,
        "serial_number": serial_number,
        "accessible": accessible,
        "known_board": is_known,
    }


def list_boards(include_unknown: bool = False) -> list[dict[str, Any]]:
    """Return connected USB serial boards, sorted by port name."""
    list_ports = _import_list_ports()
    results: list[dict[str, Any]] = []
    for info in list_ports.comports():
        device = str(getattr(info, "device", "") or "")
        # Skip macOS Bluetooth / debug pseudo-ports unless explicitly requested.
        if not include_unknown and (
            "Bluetooth-Incoming-Port" in device or "debug-console" in device
        ):
            continue
        entry = _classify_port(info)
        if include_unknown or entry["known_board"] or entry["vid"] is not None:
            results.append(entry)
    results.sort(key=lambda item: item["port"])
    return results


def find_board_by_port(port: str) -> dict[str, Any] | None:
    """Look up a connected board entry by exact device path."""
    target = port.strip()
    if not target:
        return None
    for entry in list_boards(include_unknown=True):
        if entry["port"] == target:
            return entry
    return None


def validate_port_path(port: str) -> str:
    """Validate that a port string looks like a real serial device and is currently connected."""
    clean = str(port or "").strip()
    if not clean:
        raise ToolError(errors.INVALID_ARGUMENT, "port is required.")
    if "\x00" in clean or ".." in clean:
        raise ToolError(errors.PORT_NOT_ALLOWED, f"Invalid serial port path: {clean!r}")

    system = platform.system()
    if system == "Windows":
        upper = clean.upper()
        if not (upper.startswith("COM") and upper[3:].isdigit()):
            raise ToolError(
                errors.PORT_NOT_ALLOWED,
                f"Port {clean!r} is not a valid Windows COM port.",
                "Run hw_list_boards to see connected COM ports.",
            )
    else:
        if not clean.startswith("/dev/"):
            raise ToolError(
                errors.PORT_NOT_ALLOWED,
                f"Port {clean!r} must be a /dev/... serial device.",
                "Run hw_list_boards to see connected serial ports.",
            )

    found = find_board_by_port(clean)
    if found is None:
        raise ToolError(
            errors.PORT_NOT_FOUND,
            f"Serial port {clean!r} is not currently connected.",
            "Run hw_list_boards to list connected boards and their current ports.",
        )
    if found.get("accessible") is False:
        raise ToolError(
            errors.PERMISSION_DENIED_UUCP,
            f"No read/write permission on {clean!r}.",
            "On Linux, add your user to the uucp or dialout group and log back in.",
        )
    return clean
