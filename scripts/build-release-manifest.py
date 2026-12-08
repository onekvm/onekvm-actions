#!/usr/bin/env python3
"""Aggregate per-target extension CI artifacts into a verified GitHub Release directory."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_sha256sums(path: Path) -> dict[str, str]:
    sums: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line)
        if not m:
            raise ValueError(f"invalid SHA256SUMS line in {path}: {raw!r}")
        digest, name = m.group(1).lower(), Path(m.group(2)).name
        sums[name] = digest
    return sums


def extract_target_id(dir_name: str, prefix: str, target_version: str) -> str:
    lead = f"{prefix}-"
    tail = f"-{target_version}"
    if not (dir_name.startswith(lead) and dir_name.endswith(tail)):
        raise ValueError(
            f"artifact directory {dir_name!r} does not match {lead}<target>{tail}"
        )
    target = dir_name[len(lead) : len(dir_name) - len(tail)]
    if not target:
        raise ValueError(f"empty target id in artifact directory {dir_name!r}")
    return target


def aggregate(
    artifacts_dir: Path,
    output_dir: Path,
    *,
    extension_id: str,
    repository: str,
    tag: str,
    commit: str,
    target_version: str,
    scope: str,
    artifact_prefix: str,
) -> dict:
    if scope not in ("arch", "all", "machine"):
        raise ValueError(f"invalid scope: {scope!r}")

    output_dir.mkdir(parents=True, exist_ok=True)
    dirs = sorted(p for p in artifacts_dir.iterdir() if p.is_dir())
    if not dirs:
        raise ValueError(f"no artifact directories found under {artifacts_dir}")

    staged_hashes: dict[str, str] = {}
    assets_by_target: dict[str, list[dict[str, str]]] = {}
    bundles: list[dict[str, str]] = []
    public_keys: set[str] = set()

    def stage_file(src: Path) -> str:
        digest = sha256_file(src)
        name = src.name
        if name in staged_hashes:
            if staged_hashes[name] != digest:
                raise ValueError(
                    f"conflicting SHA-256 for duplicate asset {name}: "
                    f"{staged_hashes[name]} vs {digest}"
                )
        else:
            shutil.copy2(src, output_dir / name)
            staged_hashes[name] = digest
        return digest

    for target_dir in dirs:
        target_id = extract_target_id(target_dir.name, artifact_prefix, target_version)
        sums_file = target_dir / "SHA256SUMS"
        if not sums_file.is_file():
            raise ValueError(f"missing SHA256SUMS in {target_dir}")
        expected_sums = parse_sha256sums(sums_file)

        ipks = sorted(target_dir.glob("*.ipk"))
        if not ipks:
            raise ValueError(f"no .ipk files in {target_dir}")

        target_assets: list[dict[str, str]] = []
        for ipk in ipks:
            digest = stage_file(ipk)
            expected = expected_sums.get(ipk.name)
            if expected is None:
                raise ValueError(f"{ipk.name} missing from {sums_file}")
            if expected != digest:
                raise ValueError(
                    f"SHA-256 mismatch for {ipk}: expected {expected}, got {digest}"
                )
            target_assets.append({"name": ipk.name, "sha256": digest})
        assets_by_target[target_id] = target_assets

        for bundle in sorted(target_dir.glob("*.ipks")):
            digest = stage_file(bundle)
            bundles.append({"target": target_id, "name": bundle.name, "sha256": digest})

        for key_name in ("publisher-public.asc", "demo-publisher-public.asc"):
            key_path = target_dir / key_name
            if key_path.is_file():
                stage_file(key_path)
                public_keys.add(key_name)

    manifest = {
        "schema_version": 1,
        "extension_id": extension_id,
        "repository": repository,
        "tag": tag,
        "commit": commit,
        "target_version": target_version,
        "scope": scope,
        "assets": assets_by_target,
        "bundles": bundles,
    }
    manifest_path = output_dir / "release-manifest.json"
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=False) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    staged_hashes["release-manifest.json"] = hashlib.sha256(manifest_bytes).hexdigest()

    sums_lines = [f"{staged_hashes[name]}  {name}\n" for name in sorted(staged_hashes)]
    (output_dir / "SHA256SUMS.txt").write_text("".join(sums_lines), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--extension-id", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--target-version", required=True)
    parser.add_argument("--scope", default="arch")
    parser.add_argument("--artifact-prefix", default="onekvm-extension")
    args = parser.parse_args()

    manifest = aggregate(
        args.artifacts_dir,
        args.output_dir,
        extension_id=args.extension_id,
        repository=args.repository,
        tag=args.tag,
        commit=args.commit,
        target_version=args.target_version,
        scope=args.scope,
        artifact_prefix=args.artifact_prefix,
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
