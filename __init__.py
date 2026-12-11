"""Hermes Hardware plugin: Arduino, ESP32, Raspberry Pi Pico, and STM32 workbench.

Derived from omarchy-hardware (https://github.com/sergiudanstan/omarchy-hardware).
Provides cross-platform USB board discovery, manufacturer-documented board pinout
profiles, deterministic electrical wiring safety checks, a 34-part I2C peripheral
identifier, bounded serial I/O, and confirm-gated arduino-cli compile/upload.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SKILL_NAME = "hardware-workbench"
SKILL_DESCRIPTION = "Safe workflow for wiring, probing, and flashing dev boards."
SKILL_MD = Path(__file__).resolve().parent / "skills" / SKILL_NAME / "SKILL.md"


def register(ctx) -> None:
    """Register hardware tools, slash command, CLI command, and workflow skill."""
    from . import cli, tools

    tools.register_tools(ctx)

    ctx.register_command(
        "hardware",
        cli.make_slash_handler(ctx),
        description="Show connected dev boards, arduino-cli status, or bundled board profiles",
        args_hint="[profiles]",
    )
    ctx.register_cli_command(
        name="hardware",
        help="Embedded hardware workbench: list boards, pinout profiles, and diagnostics",
        setup_fn=cli.setup_parser,
        handler_fn=cli.handle,
        description="List connected USB dev boards, bundled pinout profiles, and environment status.",
    )
    try:
        ctx.register_skill(name=SKILL_NAME, path=SKILL_MD, description=SKILL_DESCRIPTION)
    except Exception as exc:
        logger.warning("hardware: could not register %s skill (%s); tools remain active.", SKILL_NAME, exc)
