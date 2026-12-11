"""Bounded, safety-checked serial I/O for connected development boards."""

from __future__ import annotations

import time
from typing import Any

from . import boards, errors
from .errors import ToolError

MIN_BAUD = 300
MAX_BAUD = 2_000_000
MAX_DURATION_SEC = 30.0
MAX_READ_BYTES = 65_536
MAX_WRITE_BYTES = 4_096


def _import_serial():
    try:
        import serial  # type: ignore[import-untyped]
    except ImportError as exc:
        raise ToolError(
            errors.TOOL_MISSING,
            "pyserial is not installed in the Hermes Python environment.",
            "Reinstall the hardware plugin with dependencies.",
        ) from exc
    return serial


def _validate_baud(baud: int | None, port: str) -> int:
    if baud is None:
        found = boards.find_board_by_port(port)
        return int(found["default_baud"]) if found and found.get("default_baud") else 115200
    if not isinstance(baud, int) or isinstance(baud, bool) or not (MIN_BAUD <= baud <= MAX_BAUD):
        raise ToolError(
            errors.INVALID_ARGUMENT,
            f"baud must be an integer between {MIN_BAUD} and {MAX_BAUD}, got {baud!r}.",
        )
    return baud


def _clamp_duration(duration_sec: float | int | None, default: float = 2.0) -> float:
    if duration_sec is None:
        return default
    if isinstance(duration_sec, bool) or not isinstance(duration_sec, (int, float)):
        raise ToolError(errors.INVALID_ARGUMENT, f"duration_sec must be a number, got {duration_sec!r}.")
    val = float(duration_sec)
    if val <= 0 or val > MAX_DURATION_SEC:
        raise ToolError(
            errors.INVALID_ARGUMENT,
            f"duration_sec must be in (0, {MAX_DURATION_SEC}], got {val}.",
        )
    return val


def _clamp_max_bytes(max_bytes: int | None, default: int = 16_384) -> int:
    if max_bytes is None:
        return default
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not (1 <= max_bytes <= MAX_READ_BYTES):
        raise ToolError(
            errors.INVALID_ARGUMENT,
            f"max_bytes must be an integer between 1 and {MAX_READ_BYTES}, got {max_bytes!r}.",
        )
    return max_bytes


def read_serial(
    port: str,
    baud: int | None = None,
    duration_sec: float = 2.0,
    max_bytes: int = 16_384,
) -> dict[str, Any]:
    """Capture bounded serial output from a connected board."""
    clean_port = boards.validate_port_path(port)
    clean_baud = _validate_baud(baud, clean_port)
    clean_dur = _clamp_duration(duration_sec, default=2.0)
    clean_max = _clamp_max_bytes(max_bytes, default=16_384)
    serial = _import_serial()

    buf = bytearray()
    truncated = False
    deadline = time.monotonic() + clean_dur

    try:
        with serial.Serial(clean_port, baudrate=clean_baud, timeout=0.1) as ser:
            while time.monotonic() < deadline and len(buf) < clean_max:
                remaining = clean_max - len(buf)
                waiting = getattr(ser, "in_waiting", 0) or 0
                to_read = min(remaining, max(waiting, 1))
                chunk = ser.read(to_read)
                if chunk:
                    buf.extend(chunk)
            if len(buf) >= clean_max:
                truncated = True
    except PermissionError as exc:
        raise ToolError(
            errors.PERMISSION_DENIED_UUCP,
            f"Permission denied opening {clean_port}: {exc}",
            "On Linux, add your user to uucp/dialout and log back in.",
        ) from exc
    except OSError as exc:
        msg = str(exc)
        if "busy" in msg.lower() or "in use" in msg.lower():
            raise ToolError(
                errors.PORT_BUSY,
                f"Serial port {clean_port} is busy.",
                "Close Arduino Serial Monitor or other serial terminals first.",
            ) from exc
        raise ToolError(errors.SERIAL_ERROR, f"Serial read failed on {clean_port}: {exc}") from exc

    text = bytes(buf).decode("utf-8", errors="replace")
    return {
        "port": clean_port,
        "baud": clean_baud,
        "bytes_read": len(buf),
        "truncated": truncated,
        "output": text,
    }


def write_serial(
    port: str,
    data: str,
    baud: int | None = None,
    confirm: bool = False,
    append_newline: bool = True,
    wait_reply_sec: float = 1.0,
    max_bytes: int = 8_192,
) -> dict[str, Any]:
    """Write a bounded UTF-8 payload to a connected board (requires confirm=True)."""
    if confirm is not True:
        raise ToolError(
            errors.UNCONFIRMED,
            "Serial write requires confirm=true after user approval.",
            "Ask the user before sending commands to physical hardware, then re-call with confirm=true.",
        )
    if not isinstance(data, str):
        raise ToolError(errors.INVALID_ARGUMENT, "data must be a string.")
    payload_str = data + ("\n" if append_newline and not data.endswith("\n") else "")
    payload = payload_str.encode("utf-8")
    if len(payload) > MAX_WRITE_BYTES:
        raise ToolError(
            errors.WRITE_TOO_LARGE,
            f"Payload is {len(payload)} bytes; maximum is {MAX_WRITE_BYTES} bytes.",
        )

    clean_port = boards.validate_port_path(port)
    clean_baud = _validate_baud(baud, clean_port)
    clean_wait = 0.0 if wait_reply_sec == 0 else _clamp_duration(wait_reply_sec, default=1.0)
    clean_max = _clamp_max_bytes(max_bytes, default=8_192)
    serial = _import_serial()

    reply_buf = bytearray()
    try:
        with serial.Serial(clean_port, baudrate=clean_baud, timeout=0.1, write_timeout=2.0) as ser:
            written = ser.write(payload)
            ser.flush()
            if clean_wait > 0:
                deadline = time.monotonic() + clean_wait
                while time.monotonic() < deadline and len(reply_buf) < clean_max:
                    remaining = clean_max - len(reply_buf)
                    waiting = getattr(ser, "in_waiting", 0) or 0
                    chunk = ser.read(min(remaining, max(waiting, 1)))
                    if chunk:
                        reply_buf.extend(chunk)
    except PermissionError as exc:
        raise ToolError(
            errors.PERMISSION_DENIED_UUCP,
            f"Permission denied opening {clean_port}: {exc}",
        ) from exc
    except OSError as exc:
        raise ToolError(errors.SERIAL_ERROR, f"Serial write failed on {clean_port}: {exc}") from exc

    return {
        "port": clean_port,
        "baud": clean_baud,
        "bytes_written": int(written or 0),
        "reply": bytes(reply_buf).decode("utf-8", errors="replace"),
    }
