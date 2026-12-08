"""Tests for scripts/build-release-manifest.py."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_release_manifest", ROOT / "scripts/build-release-manifest.py"
)
MOD = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MOD)


def write_artifact(base: Path, name: str, files: dict[str, bytes]) -> Path:
    d = base / name
    d.mkdir(parents=True, exist_ok=True)
    sums = []
    for fname, data in sorted(files.items()):
        (d / fname).write_bytes(data)
        if fname.endswith(".ipk"):
            sums.append(f"{hashlib.sha256(data).hexdigest()}  {fname}\n")
    (d / "SHA256SUMS").write_text("".join(sums), encoding="utf-8")
    return d


class BuildReleaseManifestTests(unittest.TestCase):
    def test_aggregates_multi_arch_artifacts_and_dedups_shared_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            out = root / "release"
            pub_key = b"-----BEGIN PGP PUBLIC KEY BLOCK-----\ndemo\n"
            write_artifact(
                artifacts,
                "onekvm-extension-riscv64_c906-0.2.0-preview",
                {
                    "onekvm-extension-tailscale_1.106.4-r12_riscv64_c906.ipk": b"rv-ext",
                    "tailscale_1.106.4-r0.onekvm1_riscv64_c906.ipk": b"rv-bin",
                    "onekvm-extension-tailscale-riscv64_c906-0.2.0-preview.ipks": b"rv-bundle",
                    "publisher-public.asc": pub_key,
                },
            )
            write_artifact(
                artifacts,
                "onekvm-extension-aarch64_cortex-a53-0.2.0-preview",
                {
                    "onekvm-extension-tailscale_1.106.4-r12_aarch64_cortex-a53.ipk": b"arm64-ext",
                    "tailscale_1.106.4-r0.onekvm1_aarch64_cortex-a53.ipk": b"arm64-bin",
                    "onekvm-extension-tailscale-aarch64_cortex-a53-0.2.0-preview.ipks": b"arm64-bundle",
                    "publisher-public.asc": pub_key,
                },
            )

            manifest = MOD.aggregate(
                artifacts,
                out,
                extension_id="tailscale",
                repository="onekvm/onekvm-extension-tailscale",
                tag="v1.106.4",
                commit="1234567890abcdef",
                target_version="0.2.0-preview",
                scope="arch",
                artifact_prefix="onekvm-extension",
            )
            self.assertEqual(manifest["extension_id"], "tailscale")
            self.assertEqual(sorted(manifest["assets"].keys()), ["aarch64_cortex-a53", "riscv64_c906"])
            self.assertEqual(len(manifest["bundles"]), 2)
            self.assertTrue((out / "release-manifest.json").is_file())
            self.assertTrue((out / "SHA256SUMS.txt").is_file())
            self.assertEqual(json.loads((out / "release-manifest.json").read_text())["tag"], "v1.106.4")

    def test_rejects_tampered_ipk_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            out = root / "release"
            d = write_artifact(
                artifacts,
                "onekvm-extension-x86_64_generic-v3-0.2.0-preview",
                {"tailscale_1.106.4_x86_64_generic-v3.ipk": b"original"},
            )
            (d / "tailscale_1.106.4_x86_64_generic-v3.ipk").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                MOD.aggregate(
                    artifacts,
                    out,
                    extension_id="tailscale",
                    repository="onekvm/onekvm-extension-tailscale",
                    tag="v1.106.4",
                    commit="abc",
                    target_version="0.2.0-preview",
                    scope="arch",
                    artifact_prefix="onekvm-extension",
                )

    def test_rejects_conflicting_duplicate_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            out = root / "release"
            write_artifact(
                artifacts,
                "onekvm-extension-riscv64_c906-0.2.0-preview",
                {"shared_1.0_all.ipk": b"v1"},
            )
            write_artifact(
                artifacts,
                "onekvm-extension-aarch64_cortex-a53-0.2.0-preview",
                {"shared_1.0_all.ipk": b"v2"},
            )
            with self.assertRaisesRegex(ValueError, "conflicting SHA-256"):
                MOD.aggregate(
                    artifacts,
                    out,
                    extension_id="demo",
                    repository="onekvm/onekvm-extension-demo",
                    tag="v1.0.0",
                    commit="abc",
                    target_version="0.2.0-preview",
                    scope="arch",
                    artifact_prefix="onekvm-extension",
                )


if __name__ == "__main__":
    unittest.main()
