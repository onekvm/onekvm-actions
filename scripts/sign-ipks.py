#!/usr/bin/env python3
"""Pack, sign (ECDSA P-256 + SHA-256), and verify OneKVM .ipks v2 bundles."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

IPKS_FORMAT = "onekvm-ipks"
IPKS_VERSION = 2
MANIFEST_NAME = "bundle.json"
SIGNATURE_NAME = "bundle.json.asc"
SAFE_IPK_NAME = re.compile(r"^[A-Za-z0-9._+-]+\.ipk$")
SAFE_PKG_NAME = re.compile(r"^[a-z0-9][a-z0-9+._-]*$")
DEMO_UID = "OneKVM Demo Publisher <demo-signing@onekvm.invalid>"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_gpg(homedir: Path, args: list[str], *, input_bytes: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    cmd = ["gpg", "--batch", "--no-tty", "--homedir", str(homedir), *args]
    proc = subprocess.run(cmd, input=input_bytes, capture_output=True)
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"gpg {' '.join(args)} failed: {stderr}")
    return proc


def assert_p256_key(homedir: Path, key_id: str | None = None) -> str:
    """Verify the signing key is ECDSA P-256 (algo 19, 256-bit, nistp256) and return fingerprint."""
    list_args = ["--with-colons", "--list-secret-keys"]
    if key_id:
        list_args.append(key_id)
    out = run_gpg(homedir, list_args).stdout.decode("utf-8", errors="replace")
    fingerprint = ""
    found_p256 = False
    for line in out.splitlines():
        fields = line.split(":")
        if fields[0] in ("sec", "ssb"):
            bits = fields[2] if len(fields) > 2 else ""
            algo = fields[3] if len(fields) > 3 else ""
            curve = fields[16] if len(fields) > 16 else ""
            caps = fields[11] if len(fields) > 11 else ""
            if "s" in caps.lower():
                if bits == "256" and algo == "19" and curve == "nistp256":
                    found_p256 = True
                else:
                    raise ValueError(
                        f"signing key must be ECDSA P-256 (nistp256, 256-bit, algo 19); "
                        f"got curve={curve!r} bits={bits!r} algo={algo!r}"
                    )
        elif fields[0] == "fpr" and not fingerprint and len(fields) > 9:
            fingerprint = fields[9]
    if not found_p256 or not fingerprint:
        raise ValueError("no ECDSA P-256 signing key found in GPG keyring")
    return fingerprint


def prepare_signing_home(
    homedir: Path,
    *,
    mode: str,
    private_key_pem: str,
    passphrase: str,
    key_id: str,
) -> tuple[str, str]:
    homedir.mkdir(parents=True, exist_ok=True)
    os.chmod(homedir, 0o700)
    (homedir / "gpg.conf").write_text(
        "personal-digest-preferences SHA256\ncert-digest-algo SHA256\n",
        encoding="utf-8",
    )
    if mode == "demo":
        run_gpg(
            homedir,
            [
                "--pinentry-mode",
                "loopback",
                "--passphrase",
                "",
                "--quick-generate-key",
                DEMO_UID,
                "nistp256",
                "sign",
                "0",
            ],
        )
        signer = DEMO_UID
    elif mode == "release":
        if not private_key_pem.strip():
            raise ValueError("release signing requires ONEKVM_SIGNING_PRIVATE_KEY")
        run_gpg(
            homedir,
            ["--pinentry-mode", "loopback", "--passphrase", passphrase, "--import"],
            input_bytes=private_key_pem.encode("utf-8"),
        )
        signer = key_id.strip()
    else:
        raise ValueError(f"unsupported signing mode: {mode}")

    fingerprint = assert_p256_key(homedir, signer or None)
    return fingerprint, signer or fingerprint


def detach_sign_bytes(
    homedir: Path,
    payload: bytes,
    *,
    signer: str,
    passphrase: str,
) -> bytes:
    args = [
        "--yes",
        "--pinentry-mode",
        "loopback",
        "--passphrase",
        passphrase,
        "--local-user",
        signer,
        "--digest-algo",
        "SHA256",
        "--armor",
        "--detach-sign",
    ]
    return run_gpg(homedir, args, input_bytes=payload).stdout


def add_tar_bytes(archive: tarfile.TarFile, name: str, payload: bytes, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(name=name)
    info.size = len(payload)
    info.mode = mode
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    info.mtime = 0
    archive.addfile(info, io.BytesIO(payload))


def cmd_pack(args: argparse.Namespace) -> int:
    if not SAFE_PKG_NAME.match(args.root):
        raise ValueError(f"invalid root package name: {args.root}")

    ipk_paths = sorted((Path(p) for p in args.ipks), key=lambda p: p.name)
    if not ipk_paths:
        raise ValueError("at least one .ipk file is required")
    seen_names: set[str] = set()
    manifest_packages: list[dict[str, str]] = []
    for path in ipk_paths:
        if not path.is_file():
            raise ValueError(f"IPK file not found: {path}")
        if not SAFE_IPK_NAME.match(path.name):
            raise ValueError(f"invalid IPK filename for .ipks bundle: {path.name}")
        if path.name in seen_names:
            raise ValueError(f"duplicate IPK filename: {path.name}")
        seen_names.add(path.name)
        manifest_packages.append({"file": path.name, "sha256": sha256_file(path)})

    manifest_obj = {
        "format": IPKS_FORMAT,
        "version": IPKS_VERSION,
        "root": args.root,
        "packages": manifest_packages,
    }
    manifest_bytes = (json.dumps(manifest_obj, indent=2) + "\n").encode("utf-8")

    private_key = os.environ.get("ONEKVM_SIGNING_PRIVATE_KEY", "")
    passphrase = os.environ.get("ONEKVM_SIGNING_PASSPHRASE", "") if args.signing_mode == "release" else ""

    with tempfile.TemporaryDirectory(prefix="onekvm-sign-") as tmp:
        homedir = Path(tmp) / "gnupg"
        fingerprint, signer = prepare_signing_home(
            homedir,
            mode=args.signing_mode,
            private_key_pem=private_key,
            passphrase=passphrase,
            key_id=args.key_id,
        )
        signature_bytes = detach_sign_bytes(
            homedir,
            manifest_bytes,
            signer=signer,
            passphrase=passphrase,
        )
        public_key_bytes = run_gpg(homedir, ["--armor", "--export", signer]).stdout

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Use USTAR format so tar emits no unexpected PAX headers and strictly orders
    # bundle.json -> bundle.json.asc -> packages/<file>.ipk as required by
    # onekvm-extension-host/src/ipks.rs.
    with tarfile.open(output_path, "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        add_tar_bytes(archive, MANIFEST_NAME, manifest_bytes)
        add_tar_bytes(archive, SIGNATURE_NAME, signature_bytes)
        pkg_dir = tarfile.TarInfo(name="packages")
        pkg_dir.type = tarfile.DIRTYPE
        pkg_dir.mode = 0o755
        pkg_dir.uid = 0
        pkg_dir.gid = 0
        pkg_dir.uname = "root"
        pkg_dir.gname = "root"
        pkg_dir.mtime = 0
        archive.addfile(pkg_dir)
        for path in ipk_paths:
            add_tar_bytes(archive, f"packages/{path.name}", path.read_bytes())

    if args.export_public_key:
        pub_path = Path(args.export_public_key)
        pub_path.parent.mkdir(parents=True, exist_ok=True)
        pub_path.write_bytes(public_key_bytes)

    result = {
        "bundle": str(output_path),
        "bundle_sha256": sha256_file(output_path),
        "signing_mode": args.signing_mode,
        "fingerprint": fingerprint,
        "root": args.root,
        "packages": manifest_packages,
    }
    print(json.dumps(result, indent=2))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    bundle_path = Path(args.bundle)
    public_key_path = Path(args.public_key)
    if not bundle_path.is_file():
        raise ValueError(f"bundle not found: {bundle_path}")
    if not public_key_path.is_file():
        raise ValueError(f"public key not found: {public_key_path}")

    with tempfile.TemporaryDirectory(prefix="onekvm-verify-") as tmp:
        staging = Path(tmp)
        gnupg = staging / "gnupg"
        gnupg.mkdir()
        os.chmod(gnupg, 0o700)
        keyring = staging / "pubring.kbx"

        # Import the trusted public key into a standalone keyring.
        run_gpg(
            gnupg,
            ["--no-default-keyring", "--keyring", str(keyring), "--import", str(public_key_path)],
        )

        manifest_bytes: bytes | None = None
        signature_bytes: bytes | None = None
        verified = False
        extracted: dict[str, str] = {}

        with tarfile.open(bundle_path, "r:gz") as archive:
            for member in archive.getmembers():
                name = member.name.lstrip("./")
                if member.isdir():
                    if name != "packages":
                        raise ValueError(f"unexpected directory in IPKS: {name}")
                    continue
                if not member.isfile():
                    raise ValueError(f"non-regular entry in IPKS: {name}")
                fh = archive.extractfile(member)
                assert fh is not None
                data = fh.read()
                if name == MANIFEST_NAME:
                    if manifest_bytes is not None:
                        raise ValueError("duplicate bundle.json")
                    manifest_bytes = data
                elif name == SIGNATURE_NAME:
                    if manifest_bytes is None:
                        raise ValueError("bundle.json must precede bundle.json.asc")
                    if signature_bytes is not None:
                        raise ValueError("duplicate bundle.json.asc")
                    signature_bytes = data
                    manifest_file = staging / MANIFEST_NAME
                    sig_file = staging / SIGNATURE_NAME
                    manifest_file.write_bytes(manifest_bytes)
                    sig_file.write_bytes(signature_bytes)
                    proc = run_gpg(
                        gnupg,
                        [
                            "--no-options",
                            "--no-autostart",
                            "--no-default-keyring",
                            "--no-auto-key-retrieve",
                            "--lock-never",
                            "--trust-model",
                            "always",
                            "--status-fd",
                            "1",
                            "--keyring",
                            str(keyring),
                            "--verify",
                            str(sig_file),
                            str(manifest_file),
                        ],
                    )
                    status = proc.stdout.decode("utf-8", errors="replace")
                    validsigs = [
                        line.removeprefix("[GNUPG:] VALIDSIG ").split()
                        for line in status.splitlines()
                        if line.startswith("[GNUPG:] VALIDSIG ")
                    ]
                    if len(validsigs) != 1:
                        raise ValueError("expected exactly one VALIDSIG record")
                    # VALIDSIG fields: fpr date sig-ts exp-ts sig-ver res pubkey-algo hash-algo sig-class primary-fpr
                    fields = validsigs[0]
                    if len(fields) < 8 or fields[6] != "19" or fields[7] != "8":
                        raise ValueError(
                            f"signature must use ECDSA (19) + SHA-256 (8); got {fields[6:8]}"
                        )
                    signer_fpr = fields[0]
                    verified = True
                else:
                    if not verified:
                        raise ValueError("bundle.json.asc must precede packages/")
                    parent, _, fname = name.rpartition("/")
                    if parent != "packages" or not SAFE_IPK_NAME.match(fname):
                        raise ValueError(f"unexpected IPKS entry: {name}")
                    if fname in extracted:
                        raise ValueError(f"duplicate IPKS package: {fname}")
                    extracted[fname] = hashlib.sha256(data).hexdigest()

        if manifest_bytes is None or not verified:
            raise ValueError("IPKS bundle.json or valid signature missing")

        manifest = json.loads(manifest_bytes.decode("utf-8"))
        if manifest.get("format") != IPKS_FORMAT or manifest.get("version") != IPKS_VERSION:
            raise ValueError("unsupported IPKS manifest format/version")

        declared = {item["file"]: item["sha256"] for item in manifest.get("packages", [])}
        if not declared or set(declared) != set(extracted):
            raise ValueError("IPKS manifest package list does not match archive contents")
        for fname, expected in declared.items():
            if extracted[fname] != expected:
                raise ValueError(
                    f"SHA-256 mismatch for {fname}: expected {expected}, got {extracted[fname]}"
                )

    print(
        json.dumps(
            {
                "verified": True,
                "bundle": str(bundle_path),
                "root": manifest["root"],
                "signer_fingerprint": signer_fpr,
                "algorithm": "ECDSA-P256/SHA-256",
                "package_count": len(declared),
            },
            indent=2,
        )
    )
    return 0


def main() -> int:
    if not shutil.which("gpg"):
        print("error: gpg is required", file=sys.stderr)
        return 1

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    pack = sub.add_parser("pack", help="Pack and sign a .ipks v2 bundle")
    pack.add_argument("--root", required=True, help="Root extension package name")
    pack.add_argument("--output", required=True, help="Output .ipks path")
    pack.add_argument(
        "--signing-mode",
        choices=("demo", "release"),
        default="demo",
        help="demo generates an ephemeral P-256 key; release imports ONEKVM_SIGNING_PRIVATE_KEY",
    )
    pack.add_argument("--key-id", default="", help="Optional key ID/fingerprint for release mode")
    pack.add_argument("--export-public-key", default="", help="Write ASCII-armored public key to path")
    pack.add_argument("ipks", nargs="+", help="Input .ipk files")
    pack.set_defaults(func=cmd_pack)

    verify = sub.add_parser("verify", help="Verify a signed .ipks v2 bundle")
    verify.add_argument("--bundle", required=True, help="Path to .ipks file")
    verify.add_argument("--public-key", required=True, help="Path to ASCII-armored public key")
    verify.set_defaults(func=cmd_verify)

    args = parser.parse_args()
    try:
        return args.func(args)
    except (ValueError, RuntimeError, tarfile.TarError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
