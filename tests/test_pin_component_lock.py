#!/usr/bin/env python3
"""Unit tests for pin-component-lock.py."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pin-component-lock.py"
SPEC = importlib.util.spec_from_file_location("pin_component_lock", SCRIPT)
assert SPEC and SPEC.loader
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)

SHA = "a" * 40
SAMPLE = (
    "# key|repository|url|commit|layer|recipes|branch|extra\n"
    "tailscale|onekvm-extension-tailscale|https://github.com/onekvm/onekvm-extension-tailscale.git|"
    + "1" * 40
    + "|oe-recipes|onekvm-extension-tailscale|release/old|tailscale,onekvm-tailscale-go-native\n"
    "netbird|onekvm-extension-netbird|https://github.com/onekvm/onekvm-extension-netbird.git|"
    + "2" * 40
    + "|oe-recipes|onekvm-extension-netbird|release/old\n"
)


class PinComponentLockTests(unittest.TestCase):
    def test_updates_existing_entry_and_clears_branch(self) -> None:
        out = MOD.pin_lock_text(
            SAMPLE,
            key="tailscale",
            repo_name="onekvm-extension-tailscale",
            commit=SHA,
            recipes=["onekvm-extension-tailscale", "tailscale"],
        )
        lines = [l for l in out.splitlines() if l.startswith("tailscale|")]
        self.assertEqual(len(lines), 1)
        self.assertEqual(
            lines[0],
            f"tailscale|onekvm-extension-tailscale|file:///sources/onekvm-extension-tailscale|{SHA}|oe-recipes|onekvm-extension-tailscale||tailscale,onekvm-tailscale-go-native",
        )

    def test_appends_new_external_extension(self) -> None:
        out = MOD.pin_lock_text(
            SAMPLE,
            key="custom-vpn",
            repo_name="onekvm-extension-custom-vpn",
            commit=SHA,
            recipes=["onekvm-extension-custom-vpn", "custom-vpnd"],
        )
        lines = [l for l in out.splitlines() if l.startswith("custom-vpn|")]
        self.assertEqual(len(lines), 1)
        self.assertEqual(
            lines[0],
            f"custom-vpn|onekvm-extension-custom-vpn|file:///sources/onekvm-extension-custom-vpn|{SHA}|oe-recipes|onekvm-extension-custom-vpn||custom-vpnd",
        )

    def test_rejects_short_sha(self) -> None:
        with self.assertRaises(ValueError):
            MOD.pin_lock_text(
                SAMPLE,
                key="netbird",
                repo_name="onekvm-extension-netbird",
                commit="abc123",
                recipes=["onekvm-extension-netbird"],
            )


if __name__ == "__main__":
    unittest.main()
