"""Unit tests for the Hermes Hardware plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

# Allow importing the plugin directory as a package named `hermes_hardware`.
PLUGIN_DIR = Path(__file__).resolve().parent.parent
if str(PLUGIN_DIR.parent) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR.parent))


def _load_plugin():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "hermes_hardware_pkg",
        PLUGIN_DIR / "__init__.py",
        submodule_search_locations=[str(PLUGIN_DIR)],
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hermes_hardware_pkg"] = mod
    spec.loader.exec_module(mod)
    return mod


plugin = _load_plugin()
import importlib

tools = importlib.import_module("hermes_hardware_pkg.tools")
boards = importlib.import_module("hermes_hardware_pkg.boards")
board_profiles = importlib.import_module("hermes_hardware_pkg.board_profiles")
peripherals = importlib.import_module("hermes_hardware_pkg.peripherals")
wiring = importlib.import_module("hermes_hardware_pkg.wiring")
serial_io = importlib.import_module("hermes_hardware_pkg.serial_io")
flash = importlib.import_module("hermes_hardware_pkg.flash")


class _RecordingCtx:
    def __init__(self) -> None:
        self.tools: list[str] = []
        self.commands: list[str] = []
        self.cli_commands: list[str] = []
        self.skills: list[str] = []

    def register_tool(self, name: str, **kwargs) -> None:
        self.tools.append(name)

    def register_command(self, name: str, handler, **kwargs) -> None:
        self.commands.append(name)

    def register_cli_command(self, name: str, **kwargs) -> None:
        self.cli_commands.append(name)

    def register_skill(self, name: str, **kwargs) -> None:
        self.skills.append(name)


def test_register_matches_declared_tools() -> None:
    ctx = _RecordingCtx()
    plugin.register(ctx)
    assert ctx.tools == tools.TOOL_NAMES
    assert len(ctx.tools) == 9
    assert ctx.commands == ["hardware"]
    assert ctx.cli_commands == ["hardware"]
    assert ctx.skills == ["hardware-workbench"]


def test_board_profiles_load_cleanly() -> None:
    idx = board_profiles.index()
    ids = {p["id"] for p in idx}
    assert {"arduino_uno_r3", "esp32_devkitc", "raspberry_pi_pico", "raspberry_pi_40pin"} <= ids
    uno = board_profiles.export("arduino_uno_r3")
    assert uno["logic_voltage"] == 5.0
    assert board_profiles.profile_id_for_fqbn("arduino:avr:uno") == "arduino_uno_r3"


def test_hw_board_profile_tool() -> None:
    res = json.loads(tools.hw_board_profile({}))
    assert res["ok"] is True
    assert len(res["profiles"]) >= 8

    uno = json.loads(tools.hw_board_profile({"fqbn": "arduino:avr:uno"}))
    assert uno["ok"] is True
    assert uno["profile"]["id"] == "arduino_uno_r3"


def test_hw_check_wiring_catches_voltage_mismatch() -> None:
    res = json.loads(
        tools.hw_check_wiring(
            {
                "profile_id": "esp32_devkitc",
                "connections": [
                    {
                        "pin": "GPIO4",
                        "part": "5V Ultrasonic Sensor",
                        "role": "digital_in",
                        "part_voltage": 5.0,
                    }
                ],
            }
        )
    )
    assert res["ok"] is True
    assert res["verdict"] == "fail"
    assert any(f["severity"] == "error" for f in res["findings"])


def test_hw_identify_i2c_confirms_bme280() -> None:
    res = json.loads(
        tools.hw_identify_i2c(
            {"devices": [{"address": "0x76", "id": {"0xd0": "0x60"}}]}
        )
    )
    assert res["ok"] is True
    matches = res["matches"]
    assert len(matches) == 1
    assert any(c["name"] == "BME280" for c in matches[0]["confirmed"])


def test_hw_serial_write_requires_confirm() -> None:
    res = json.loads(
        tools.hw_serial_write({"port": "/dev/ttyACM0", "data": "PING", "confirm": False})
    )
    assert res["ok"] is False
    assert res["error"]["code"] == "UNCONFIRMED"


def test_hw_upload_sketch_requires_confirm() -> None:
    res = json.loads(
        tools.hw_upload_sketch(
            {
                "sketch_path": str(PLUGIN_DIR / "templates" / "hw_probe"),
                "fqbn": "arduino:avr:uno",
                "port": "/dev/ttyACM0",
                "confirm": False,
            }
        )
    )
    assert res["ok"] is False
    assert res["error"]["code"] == "FLASH_UNCONFIRMED"


def test_hw_list_boards_with_mocked_ports() -> None:
    fake_port = SimpleNamespace(
        device="/dev/cu.usbmodem1101",
        vid=0x2341,
        pid=0x0043,
        product="Arduino Uno",
        manufacturer="Arduino LLC",
        description="Arduino Uno",
        serial_number="123456",
    )
    fake_list_ports = SimpleNamespace(comports=lambda: [fake_port])
    with mock.patch.object(boards, "_import_list_ports", return_value=fake_list_ports):
        res = json.loads(tools.hw_list_boards({}))
    assert res["ok"] is True
    assert len(res["boards"]) == 1
    assert res["boards"][0]["board_type"] == "arduino_uno"
    assert res["boards"][0]["profile_id"] == "arduino_uno_r3"


def test_hw_lab_report_succeeds_without_hardware() -> None:
    fake_list_ports = SimpleNamespace(comports=lambda: [])
    with mock.patch.object(boards, "_import_list_ports", return_value=fake_list_ports):
        res = json.loads(tools.hw_lab_report({}))
    assert res["ok"] is True
    assert res["board_profiles_count"] >= 8
    assert res["i2c_catalog_count"] >= 30


def test_cli_profiles_and_slash_command(capsys) -> None:
    cli_mod = importlib.import_module("hermes_hardware_pkg.cli")
    rc = cli_mod.handle(SimpleNamespace(hardware_action="profiles", json=False))
    assert rc == 0
    out = capsys.readouterr().out
    assert "arduino_uno_r3" in out
    assert "5.0V" in out

    slash = cli_mod.make_slash_handler(None)
    reply = slash("profiles")
    assert "esp32_devkitc" in reply
    assert "3.3V" in reply


@pytest.mark.parametrize("value", [None, False, 0, 1, "false", "true", [], [True], {"approved": True}])
def test_write_and_upload_refuse_non_boolean_true_without_device_access(value) -> None:
    """Malformed confirmations must fail before discovering or opening a device."""
    with (
        mock.patch.object(boards, "validate_port_path", side_effect=AssertionError("device access forbidden")),
        mock.patch.object(flash, "find_arduino_cli", side_effect=AssertionError("CLI access forbidden")),
        mock.patch.object(serial_io, "_import_serial", side_effect=AssertionError("serial access forbidden")),
        mock.patch.object(flash, "_run_cli", side_effect=AssertionError("subprocess forbidden")),
    ):
        write = json.loads(tools.hw_serial_write({"port": "synthetic", "data": "", "confirm": value}))
        upload = json.loads(tools.hw_upload_sketch({"port": "synthetic", "confirm": value}))
    assert write["ok"] is False and write["error"]["code"] == "UNCONFIRMED"
    assert upload["ok"] is False and upload["error"]["code"] == "FLASH_UNCONFIRMED"


def test_literal_true_is_forwarded_to_mocked_approval_boundary() -> None:
    """The positive control replaces both operations; it never touches hardware."""
    with (
        mock.patch.object(serial_io, "write_serial", return_value={"written": 0}) as write,
        mock.patch.object(flash, "upload_sketch", return_value={"uploaded": False}) as upload,
    ):
        assert json.loads(tools.hw_serial_write({"confirm": True}))["ok"] is True
        assert json.loads(tools.hw_upload_sketch({"confirm": True}))["ok"] is True
        assert write.call_args.kwargs["confirm"] is True
        assert upload.call_args.kwargs["confirm"] is True
