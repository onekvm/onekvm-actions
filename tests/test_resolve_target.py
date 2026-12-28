"""Tests for targets.json and scripts/resolve-target.py."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/resolve-target.py"

spec = importlib.util.spec_from_file_location("resolve_target", SCRIPT)
assert spec and spec.loader
resolve_target = importlib.util.module_from_spec(spec)
spec.loader.exec_module(resolve_target)


class ResolveTargetTests(unittest.TestCase):
    def test_version_file_matches_default_target(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        registry = resolve_target.load_registry(ROOT / "targets.json")
        self.assertEqual(version, "0.2.0-preview")
        self.assertEqual(registry["default_target"], version)
        self.assertIn(version, registry["targets"])

    def test_default_resolution_uses_preview_target(self):
        registry = resolve_target.load_registry(ROOT / "targets.json")
        result = resolve_target.resolve(
            registry,
            repository_name="onekvm-extension-tailscale",
            extension_id="tailscale",
        )
        self.assertEqual(result["target_version"], "0.2.0-preview")
        self.assertEqual(result["system_version"], "0.2.0")
        self.assertEqual(result["release_channel"], "preview")
        self.assertEqual(result["distro_repo"], "onekvm/onekvm-distro")
        self.assertEqual(result["distro_ref"], "main")
        self.assertEqual(result["recipes"], "onekvm-extension-tailscale")
        self.assertEqual(result["scope"], "arch")
        self.assertEqual(len(json.loads(result["machines"])), 5)
        self.assertEqual(
            json.loads(result["build_targets"]),
            [
                {"id": "riscv64_c906", "machine": "onekvm-nanokvm"},
                {"id": "aarch64_cortex-a53", "machine": "onekvm-nanokvm-pro"},
                {"id": "arm_cortex-a7t2hf-neon-vfpv4", "machine": "onekvm-picokvm"},
                {"id": "x86_64_generic-v3", "machine": "onekvm-qemux86-64"},
            ],
        )
        self.assertTrue(result["x86_image_url"].endswith("/ci-x86-0.2.0-preview-20261228/onekvm-qemux86-64-ci-0.2.0-preview.tar.zst"))
        self.assertEqual(result["x86_image_sha256"], "08111b7aeb14f6bb67217f4761906257aef9c23cfc9b8a1d5d9bf51d491b83c5")

    def test_overrides_and_cli_github_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "github_output"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--target-version",
                    "0.2.0-preview",
                    "--machines",
                    '["onekvm-nanokvm","onekvm-nanokvm-pro"]',
                    "--distro-ref",
                    "v0.2.0-preview",
                    "--sstate-mirrors",
                    "https://sstate.example.com/all",
                    "--hashserve-upstream",
                    "hashserv.example.com:8686",
                    "--repository-name",
                    "onekvm-extension-samba",
                    "--recipes",
                    "onekvm-extension-samba onekvm-samba-runtime",
                    "--x86-image-url",
                    "https://example.com/x86.tar.zst",
                    "--x86-image-sha256",
                    "AB" * 32,
                    "--github-output",
                    str(out),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(proc.returncode, 0)
            lines = dict(line.split("=", 1) for line in out.read_text().splitlines())
            self.assertEqual(lines["distro_ref"], "v0.2.0-preview")
            self.assertEqual(lines["scope"], "machine")
            self.assertEqual(lines["machines"], '["onekvm-nanokvm","onekvm-nanokvm-pro"]')
            self.assertEqual(
                json.loads(lines["build_targets"]),
                [
                    {"id": "onekvm-nanokvm", "machine": "onekvm-nanokvm"},
                    {"id": "onekvm-nanokvm-pro", "machine": "onekvm-nanokvm-pro"},
                ],
            )
            self.assertEqual(lines["sstate_mirrors"], "https://sstate.example.com/all")
            self.assertEqual(lines["hashserve_upstream"], "hashserv.example.com:8686")
            self.assertEqual(lines["recipes"], "onekvm-extension-samba onekvm-samba-runtime")
            self.assertEqual(lines["x86_image_url"], "https://example.com/x86.tar.zst")
            self.assertEqual(lines["x86_image_sha256"], "ab" * 32)

    def test_target_without_prebuilt_image(self):
        registry = resolve_target.load_registry(ROOT / "targets.json")
        entry = registry["targets"]["0.2.0-preview"]
        del entry["x86_image_url"]
        del entry["x86_image_sha256"]
        result = resolve_target.resolve(registry)
        self.assertEqual(result["x86_image_url"], "")
        self.assertEqual(result["x86_image_sha256"], "")
        with self.assertRaisesRegex(ValueError, "x86_image_sha256"):
            resolve_target.resolve(registry, x86_image_url="https://example.com/x86.tar.zst")

    def test_scope_modes(self):
        registry = resolve_target.load_registry(ROOT / "targets.json")
        arch_filtered = resolve_target.resolve(
            registry,
            scope="arch",
            architectures_json='["aarch64_cortex-a53","x86_64_generic-v3"]',
        )
        self.assertEqual(arch_filtered["scope"], "arch")
        self.assertEqual(
            json.loads(arch_filtered["build_targets"]),
            [
                {"id": "aarch64_cortex-a53", "machine": "onekvm-nanokvm-pro"},
                {"id": "x86_64_generic-v3", "machine": "onekvm-qemux86-64"},
            ],
        )

        allarch = resolve_target.resolve(registry, scope="all")
        self.assertEqual(allarch["scope"], "all")
        self.assertEqual(
            json.loads(allarch["build_targets"]),
            [{"id": "all", "machine": "onekvm-qemux86-64"}],
        )

        per_machine = resolve_target.resolve(registry, scope="machine")
        self.assertEqual(per_machine["scope"], "machine")
        self.assertEqual(len(json.loads(per_machine["build_targets"])), 5)

    def test_invalid_inputs_are_rejected(self):
        registry = resolve_target.load_registry(ROOT / "targets.json")
        for kwargs, msg in (
            ({"target_version": "9.9.9"}, "unknown target_version"),
            ({"scope": "bogus"}, "invalid scope"),
            ({"scope": "arch", "machines_json": '["onekvm-nanokvm"]'}, "requires scope=machine"),
            ({"scope": "machine", "architectures_json": '["aarch64_cortex-a53"]'}, "requires scope=arch"),
            ({"machines_json": '["onekvm-nanokvm"]', "architectures_json": '["aarch64_cortex-a53"]'}, "both machines and architectures"),
            ({"architectures_json": '["mips64"]'}, "unsupported architecture"),
            ({"architectures_json": "[]"}, "non-empty JSON array"),
            ({"machines_json": '["onekvm-unknown"]'}, "unsupported machine"),
            ({"machines_json": "[]"}, "non-empty JSON array"),
            ({"distro_repo": "bad repo"}, "invalid distro_repo"),
            ({"recipes": "bad;recipe"}, "invalid recipe name"),
            ({"x86_image_sha256": "bad"}, "x86_image_sha256"),
            ({"x86_image_url": "file:///tmp/x86.tar.zst"}, "x86_image_url"),
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaisesRegex(ValueError, msg):
                    resolve_target.resolve(registry, **kwargs)


if __name__ == "__main__":
    unittest.main()
