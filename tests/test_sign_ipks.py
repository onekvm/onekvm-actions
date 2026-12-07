"""Tests for ECDSA P-256 .ipks v2 packing, signing, and verification."""

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIGN_SCRIPT = ROOT / "scripts/sign-ipks.py"


def make_dummy_ipk(path: Path, payload: bytes = b"dummy-ipk-payload") -> None:
    path.write_bytes(payload)


@unittest.skipUnless(shutil.which("gpg"), "gpg not installed")
class SignIpksTests(unittest.TestCase):
    def run_tool(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        merged = dict(os.environ)
        if env:
            merged.update(env)
        return subprocess.run(
            [sys.executable, str(SIGN_SCRIPT), *args],
            capture_output=True,
            text=True,
            env=merged,
            timeout=60,
        )

    def test_demo_pack_verify_and_tamper_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ipk = root / "onekvm-extension-demo_0.2.0-r0_all.ipk"
            make_dummy_ipk(ipk)
            bundle = root / "demo.ipks"
            pubkey = root / "demo-public.asc"

            pack = self.run_tool(
                "pack",
                "--root",
                "onekvm-extension-demo",
                "--output",
                str(bundle),
                "--signing-mode",
                "demo",
                "--export-public-key",
                str(pubkey),
                str(ipk),
            )
            self.assertEqual(pack.returncode, 0, pack.stderr)
            pack_data = json.loads(pack.stdout)
            self.assertEqual(pack_data["signing_mode"], "demo")
            self.assertEqual(pack_data["root"], "onekvm-extension-demo")
            self.assertEqual(len(pack_data["fingerprint"]), 40)

            # Verify archive member ordering required by onekvm-extension-host.
            with tarfile.open(bundle, "r:gz") as archive:
                names = [m.name for m in archive.getmembers()]
            self.assertEqual(
                names,
                ["bundle.json", "bundle.json.asc", "packages", f"packages/{ipk.name}"],
            )

            verify = self.run_tool("verify", "--bundle", str(bundle), "--public-key", str(pubkey))
            self.assertEqual(verify.returncode, 0, verify.stderr)
            verify_data = json.loads(verify.stdout)
            self.assertTrue(verify_data["verified"])
            self.assertEqual(verify_data["algorithm"], "ECDSA-P256/SHA-256")
            self.assertEqual(verify_data["signer_fingerprint"], pack_data["fingerprint"])

            # Tampering with a packaged IPK must fail verification.
            tampered = root / "tampered.ipks"
            with tarfile.open(bundle, "r:gz") as zin, tarfile.open(
                tampered, "w:gz", format=tarfile.USTAR_FORMAT
            ) as zout:
                for member in zin.getmembers():
                    data = zin.extractfile(member).read() if member.isfile() else b""
                    if member.name.endswith(".ipk"):
                        data += b"tampered"
                        member.size = len(data)
                    zout.addfile(member, io.BytesIO(data) if member.isfile() else None)
            bad = self.run_tool("verify", "--bundle", str(tampered), "--public-key", str(pubkey))
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("SHA-256 mismatch", bad.stderr)

    def test_release_mode_imports_p256_key_and_rejects_non_p256(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ipk = root / "onekvm-extension-demo_0.2.0-r0_all.ipk"
            make_dummy_ipk(ipk)

            # Generate a real P-256 release key with a passphrase.
            p256_home = root / "p256"
            p256_home.mkdir(mode=0o700)
            subprocess.run(
                [
                    "gpg", "--batch", "--no-tty", "--homedir", str(p256_home),
                    "--pinentry-mode", "loopback", "--passphrase", "test-pass",
                    "--quick-generate-key", "Release Test <rel@onekvm.invalid>",
                    "nistp256", "sign", "0",
                ],
                check=True,
                capture_output=True,
            )
            priv = subprocess.check_output(
                [
                    "gpg", "--batch", "--no-tty", "--homedir", str(p256_home),
                    "--pinentry-mode", "loopback", "--passphrase", "test-pass",
                    "--armor", "--export-secret-keys",
                ],
                text=True,
            )
            bundle = root / "release.ipks"
            pubkey = root / "release-public.asc"
            pack = self.run_tool(
                "pack",
                "--root",
                "onekvm-extension-demo",
                "--output",
                str(bundle),
                "--signing-mode",
                "release",
                "--export-public-key",
                str(pubkey),
                str(ipk),
                env={"ONEKVM_SIGNING_PRIVATE_KEY": priv, "ONEKVM_SIGNING_PASSPHRASE": "test-pass"},
            )
            self.assertEqual(pack.returncode, 0, pack.stderr)
            verify = self.run_tool("verify", "--bundle", str(bundle), "--public-key", str(pubkey))
            self.assertEqual(verify.returncode, 0, verify.stderr)

            # Non-P-256 keys (e.g. ed25519) must be rejected per OneKVM verification policy.
            ed_home = root / "ed"
            ed_home.mkdir(mode=0o700)
            subprocess.run(
                [
                    "gpg", "--batch", "--no-tty", "--homedir", str(ed_home),
                    "--pinentry-mode", "loopback", "--passphrase", "",
                    "--quick-generate-key", "Wrong Algo <ed@onekvm.invalid>",
                    "ed25519", "sign", "0",
                ],
                check=True,
                capture_output=True,
            )
            ed_priv = subprocess.check_output(
                [
                    "gpg", "--batch", "--no-tty", "--homedir", str(ed_home),
                    "--pinentry-mode", "loopback", "--passphrase", "",
                    "--armor", "--export-secret-keys",
                ],
                text=True,
            )
            rejected = self.run_tool(
                "pack",
                "--root",
                "onekvm-extension-demo",
                "--output",
                str(root / "bad.ipks"),
                "--signing-mode",
                "release",
                str(ipk),
                env={"ONEKVM_SIGNING_PRIVATE_KEY": ed_priv, "ONEKVM_SIGNING_PASSPHRASE": ""},
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("ECDSA P-256", rejected.stderr)


if __name__ == "__main__":
    unittest.main()
