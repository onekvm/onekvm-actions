#!/usr/bin/env python3
"""Resolve a OneKVM target version from targets.json for reusable workflows."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
KNOWN_MACHINES = {
    "onekvm-nanokvm",
    "onekvm-nanokvm-pro",
    "onekvm-nanokvm-go",
    "onekvm-picokvm",
    "onekvm-qemux86-64",
}
SAFE_REF = re.compile(r"^[A-Za-z0-9._/@+-]+$")
SAFE_REPO = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


def load_registry(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("targets"), dict):
        raise ValueError(f"invalid targets registry: {path}")
    return data


def resolve(
    registry: dict,
    *,
    target_version: str = "",
    machines_json: str = "",
    distro_repo: str = "",
    distro_ref: str = "",
    sstate_mirrors: str = "",
    hashserve_upstream: str = "",
    repository_name: str = "",
    extension_id: str = "",
    recipes: str = "",
    x86_image_url: str = "",
    x86_image_sha256: str = "",
) -> dict[str, str]:
    version = target_version.strip() or registry.get("default_target", "")
    targets = registry["targets"]
    if version not in targets:
        known = ", ".join(sorted(targets))
        raise ValueError(f"unknown target_version '{version}' (known: {known})")

    entry = targets[version]
    resolved_repo = (distro_repo or entry["distro_repo"]).strip()
    resolved_ref = (distro_ref or entry["distro_ref"]).strip()
    if not SAFE_REPO.match(resolved_repo):
        raise ValueError(f"invalid distro_repo: {resolved_repo}")
    if not SAFE_REF.match(resolved_ref):
        raise ValueError(f"invalid distro_ref: {resolved_ref}")

    if machines_json.strip():
        try:
            machines = json.loads(machines_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f"machines must be a JSON array: {exc}") from exc
        if not isinstance(machines, list) or not machines:
            raise ValueError("machines must be a non-empty JSON array")
    else:
        machines = list(entry["machines"])

    for machine in machines:
        if not isinstance(machine, str) or machine not in KNOWN_MACHINES:
            raise ValueError(f"unsupported machine '{machine}'")

    resolved_repo_name = repository_name.strip()
    if resolved_repo_name and not SAFE_NAME.match(resolved_repo_name):
        raise ValueError(f"invalid repository_name: {resolved_repo_name}")

    resolved_ext_id = extension_id.strip()
    if resolved_ext_id and not SAFE_NAME.match(resolved_ext_id):
        raise ValueError(f"invalid extension_id: {resolved_ext_id}")

    resolved_recipes = " ".join(recipes.split())
    if resolved_recipes:
        for token in resolved_recipes.split():
            if not re.match(r"^[A-Za-z0-9+_.-]+$", token):
                raise ValueError(f"invalid recipe name: {token}")
    elif resolved_ext_id:
        resolved_recipes = f"onekvm-extension-{resolved_ext_id}"

    resolved_mirrors = sstate_mirrors.strip() or entry.get("default_sstate_mirrors", "")
    resolved_hashserve = hashserve_upstream.strip() or entry.get("default_hashserve_upstream", "")
    resolved_image_url = x86_image_url.strip() or entry.get("x86_image_url", "")
    resolved_image_sha256 = (x86_image_sha256.strip() or entry.get("x86_image_sha256", "")).lower()
    if resolved_image_url:
        parsed_url = urlsplit(resolved_image_url)
        if (parsed_url.scheme not in ("http", "https") or not parsed_url.hostname
                or any(char.isspace() for char in resolved_image_url)):
            raise ValueError("x86_image_url must be an HTTP or HTTPS URL")
    if resolved_image_url or resolved_image_sha256:
        if not resolved_image_url or not re.fullmatch(r"[0-9a-f]{64}", resolved_image_sha256):
            raise ValueError("prebuilt x86 images require a URL and a 64-digit x86_image_sha256")

    return {
        "target_version": version,
        "system_version": str(entry["system_version"]),
        "release_channel": str(entry["release_channel"]),
        "distro_repo": resolved_repo,
        "distro_ref": resolved_ref,
        "machines": json.dumps(machines, separators=(",", ":")),
        "sstate_mirrors": resolved_mirrors,
        "hashserve_upstream": resolved_hashserve,
        "repository_name": resolved_repo_name,
        "extension_id": resolved_ext_id,
        "recipes": resolved_recipes,
        "x86_image_url": resolved_image_url,
        "x86_image_sha256": resolved_image_sha256,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default=str(ROOT / "targets.json"))
    parser.add_argument("--target-version", default="")
    parser.add_argument("--machines", default="")
    parser.add_argument("--distro-repo", default="")
    parser.add_argument("--distro-ref", default="")
    parser.add_argument("--sstate-mirrors", default="")
    parser.add_argument("--hashserve-upstream", default="")
    parser.add_argument("--repository-name", default="")
    parser.add_argument("--extension-id", default="")
    parser.add_argument("--recipes", default="")
    parser.add_argument("--x86-image-url", default="")
    parser.add_argument("--x86-image-sha256", default="")
    parser.add_argument("--github-output", default=os.environ.get("GITHUB_OUTPUT", ""))
    args = parser.parse_args()

    try:
        registry = load_registry(Path(args.registry))
        result = resolve(
            registry,
            target_version=args.target_version,
            machines_json=args.machines,
            distro_repo=args.distro_repo,
            distro_ref=args.distro_ref,
            sstate_mirrors=args.sstate_mirrors,
            hashserve_upstream=args.hashserve_upstream,
            repository_name=args.repository_name,
            extension_id=args.extension_id,
            recipes=args.recipes,
            x86_image_url=args.x86_image_url,
            x86_image_sha256=args.x86_image_sha256,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as handle:
            for key, value in result.items():
                if "\n" in value:
                    raise ValueError(f"multiline output not allowed for {key}")
                handle.write(f"{key}={value}\n")
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
