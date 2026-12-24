"""CLI subcommands (`hermes hardware ...`) and chat slash command (`/hardware`)."""

from __future__ import annotations

import json
import platform
from typing import Any

from . import board_profiles, boards, flash, peripherals
from .errors import ToolError


def _format_summary() -> str:
    lines: list[str] = ["Hardware Workbench"]
    try:
        detected = boards.list_boards(include_unknown=False)
    except ToolError as exc:
        lines.append(f"  Serial discovery: unavailable ({exc.message})")
        detected = []
    else:
        if detected:
            lines.append(f"  Connected boards ({len(detected)}):")
            for b in detected:
                fqbn = b.get("fqbn") or "unknown"
                prof = f" [profile: {b['profile_id']}]" if b.get("profile_id") else ""
                lines.append(f"    - {b['port']}: {b['name']} ({fqbn}){prof}")
        else:
            lines.append("  Connected boards: none detected")

    cli = flash.find_arduino_cli()
    lines.append(f"  arduino-cli: {'available' if cli else 'not found'}")
    lines.append(
        f"  Bundled data: {len(board_profiles.index())} board profiles, "
        f"{len(peripherals.table())} I2C peripherals"
    )
    return "\n".join(lines)


def make_slash_handler(ctx: Any):
    """Return the `/hardware` chat slash command handler."""

    def _handler(args_text: str = "", **_: Any) -> str:
        sub = (args_text or "").strip().lower()
        if sub == "profiles":
            all_p = board_profiles.all_profiles()
            rows = [
                f"  - {p['id']}: {p['name']} ({all_p[p['id']]['logic_voltage']}V)"
                for p in board_profiles.index()
            ]
            return "Board profiles:\n" + "\n".join(rows)
        return _format_summary()

    return _handler


def setup_parser(parser: Any) -> None:
    sub = parser.add_subparsers(dest="hardware_action")
    p_boards = sub.add_parser("boards", help="List connected USB development boards")
    p_boards.add_argument("--all", action="store_true", help="Include unrecognised serial ports")
    p_boards.add_argument("--json", action="store_true", help="Print JSON output")

    p_profiles = sub.add_parser("profiles", help="List bundled board pinout profiles")
    p_profiles.add_argument("--json", action="store_true", help="Print JSON output")

    p_report = sub.add_parser("report", help="Print a local hardware environment report (may include device identifiers)")
    p_report.add_argument("--json", action="store_true", help="Print JSON output")


def handle(args: Any) -> int:
    action = getattr(args, "hardware_action", None) or "report"
    as_json = bool(getattr(args, "json", False))

    if action == "boards":
        try:
            items = boards.list_boards(include_unknown=bool(getattr(args, "all", False)))
        except ToolError as exc:
            print(f"Error: {exc.message}")
            return 1
        if as_json:
            print(json.dumps({"boards": items}, indent=2))
            return 0
        if not items:
            print("No connected development boards detected.")
            return 0
        for b in items:
            print(f"{b['port']}  {b['name']}  ({b.get('fqbn') or 'unknown'})")
        return 0

    if action == "profiles":
        items = board_profiles.index()
        if as_json:
            print(json.dumps({"profiles": items}, indent=2))
            return 0
        all_p = board_profiles.all_profiles()
        for p in items:
            v = all_p[p["id"]]["logic_voltage"]
            print(f"{p['id']:24s}  {p['name']} ({v}V)")
        return 0

    if as_json:
        try:
            detected = boards.list_boards(include_unknown=False)
            err = None
        except ToolError as exc:
            detected = []
            err = exc.message
        payload = {
            "platform": platform.system().lower(),
            "connected_boards": detected,
            "serial_error": err,
            "arduino_cli_available": flash.find_arduino_cli() is not None,
            "board_profiles_count": len(board_profiles.index()),
            "i2c_catalog_count": len(peripherals.table()),
        }
        print(json.dumps(payload, indent=2))
        return 0

    print(_format_summary())
    return 0
