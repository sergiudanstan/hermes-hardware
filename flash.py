"""Safe arduino-cli wrapper for compiling and confirm-gated flashing."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import boards, errors
from .errors import ToolError

FQBN_RE = re.compile(
    r"^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+(:[A-Za-z0-9_.,=-]+)?$"
)
DEFAULT_CLI_CANDIDATES = (
    "/opt/homebrew/bin/arduino-cli",
    "/usr/local/bin/arduino-cli",
    "/usr/bin/arduino-cli",
)
COMPILE_TIMEOUT_SEC = 180
UPLOAD_TIMEOUT_SEC = 180
MAX_OUTPUT_CHARS = 16_000


def find_arduino_cli(configured_path: str | None = None) -> str | None:
    """Locate arduino-cli executable without invoking a shell."""
    if configured_path:
        p = Path(configured_path).expanduser()
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
        return None
    found = shutil.which("arduino-cli")
    if found:
        return found
    for candidate in DEFAULT_CLI_CANDIDATES:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _minimal_env() -> dict[str, str]:
    keep = ("PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT")
    return {k: v for k, v in os.environ.items() if k in keep and v}


def _validate_fqbn(fqbn: str) -> str:
    clean = str(fqbn or "").strip()
    if not clean or not FQBN_RE.fullmatch(clean):
        raise ToolError(
            errors.INVALID_ARGUMENT,
            f"Invalid FQBN {fqbn!r}. Expected format like 'arduino:avr:uno' or 'esp32:esp32:esp32'.",
        )
    return clean


def _resolve_sketch_dir(sketch_path: str) -> Path:
    raw = str(sketch_path or "").strip()
    if not raw:
        raise ToolError(errors.INVALID_ARGUMENT, "sketch_path is required.")
    p = Path(raw).expanduser().resolve()
    if p.is_file() and p.suffix == ".ino":
        p = p.parent
    if not p.is_dir():
        raise ToolError(
            errors.SKETCH_NOT_ALLOWED,
            f"Sketch path {str(p)!r} does not exist or is not a directory.",
        )
    ino_files = list(p.glob("*.ino"))
    if not ino_files:
        raise ToolError(
            errors.SKETCH_NOT_ALLOWED,
            f"No .ino sketch file found in {str(p)!r}.",
        )
    return p


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + "\n... [output truncated]"


def _run_cli(argv: list[str], timeout_sec: int) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            argv,
            shell=False,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            env=_minimal_env(),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolError(
            errors.SERIAL_ERROR,
            f"arduino-cli timed out after {timeout_sec}s.",
        ) from exc
    except OSError as exc:
        raise ToolError(errors.TOOL_MISSING, f"Failed to run arduino-cli: {exc}") from exc

    return {
        "returncode": proc.returncode,
        "stdout": _truncate(proc.stdout or ""),
        "stderr": _truncate(proc.stderr or ""),
    }


def compile_sketch(
    sketch_path: str,
    fqbn: str,
    arduino_cli_path: str | None = None,
) -> dict[str, Any]:
    """Compile an Arduino/ESP32/RP2040/STM32 sketch via arduino-cli."""
    cli = find_arduino_cli(arduino_cli_path)
    if not cli:
        raise ToolError(
            errors.TOOL_MISSING,
            "arduino-cli not found on PATH or standard install locations.",
            "Install arduino-cli (e.g. brew install arduino-cli) and install the target core.",
        )
    sketch_dir = _resolve_sketch_dir(sketch_path)
    clean_fqbn = _validate_fqbn(fqbn)
    result = _run_cli([cli, "compile", "--fqbn", clean_fqbn, str(sketch_dir)], COMPILE_TIMEOUT_SEC)
    return {
        "compiled": result["returncode"] == 0,
        "fqbn": clean_fqbn,
        "sketch_dir": str(sketch_dir),
        **result,
    }


def upload_sketch(
    sketch_path: str,
    fqbn: str,
    port: str,
    confirm: bool = False,
    compile_first: bool = True,
    arduino_cli_path: str | None = None,
) -> dict[str, Any]:
    """Upload firmware to a connected board via arduino-cli (requires confirm=True)."""
    if confirm is not True:
        raise ToolError(
            errors.FLASH_UNCONFIRMED,
            "Flashing firmware replaces what is currently on the board and requires confirm=true.",
            "Show the user the target port, FQBN, and sketch path, get explicit approval, then re-call with confirm=true.",
        )
    cli = find_arduino_cli(arduino_cli_path)
    if not cli:
        raise ToolError(
            errors.TOOL_MISSING,
            "arduino-cli not found on PATH or standard install locations.",
            "Install arduino-cli and the target board core before uploading.",
        )
    sketch_dir = _resolve_sketch_dir(sketch_path)
    clean_fqbn = _validate_fqbn(fqbn)
    clean_port = boards.validate_port_path(port)

    if compile_first:
        comp = _run_cli([cli, "compile", "--fqbn", clean_fqbn, str(sketch_dir)], COMPILE_TIMEOUT_SEC)
        if comp["returncode"] != 0:
            return {
                "uploaded": False,
                "stage": "compile",
                "fqbn": clean_fqbn,
                "port": clean_port,
                "sketch_dir": str(sketch_dir),
                **comp,
            }

    up = _run_cli(
        [cli, "upload", "-p", clean_port, "--fqbn", clean_fqbn, str(sketch_dir)],
        UPLOAD_TIMEOUT_SEC,
    )
    return {
        "uploaded": up["returncode"] == 0,
        "stage": "upload",
        "fqbn": clean_fqbn,
        "port": clean_port,
        "sketch_dir": str(sketch_dir),
        **up,
    }
