# Versioning and Release Policy

English | [简体中文](VERSIONING.zh-CN.md)

`onekvm-actions` versions are aligned with OneKVM OS (`onekvm-distro`) system and
kernel ABI series so extension repositories can pin reproducible CI pipelines and
upgrade across OS releases predictably.

## Current version

- Current release: **`0.2.0-preview`** (tag `v0.2.0-preview`, floating channel tag `v0.2-preview`)
- Target OneKVM OS: `0.2.0` (`preview` channel, tracking `onekvm/onekvm-distro@main`)

## Version alignment with `onekvm-distro`

`onekvm-distro` uses `x.y.z` versioning after its first stable release:

- Changing the kernel (source, patches, config, or build inputs) increments **`y`** and resets **`z = 0`**.
- Userspace-only updates increment **`z`** (keeping the same kernel ABI and package feed directory).

`onekvm-actions` mirrors this model with two layers:

| Layer | Examples | Guarantee |
| --- | --- | --- |
| Exact immutable tags | `v0.2.0-preview`, `v0.2.0`, `v0.2.1`, `v0.3.0`, `v1.0.0` | Never moved after publication; reproducible builds |
| Floating series tags | `v0.2-preview`, `v0.2`, `v0.3`, `v1` | Fast-forward within the compatible workflow contract and OS series |
| `targets.json` (`target_version` input) | `"0.2.0-preview"`, future `"0.2.0"`, `"0.3.0"` | Maps each target OS version to its pinned `distro_ref`, `release_channel`, default machines, and optional `sstate_mirrors` |

## Future release roadmap

| Phase | `onekvm-actions` tags | `targets.json` entries | Caller recommendation |
| --- | --- | --- | --- |
| Preview (now) | `v0.2.0-preview` + floating `v0.2-preview` | `0.2.0-preview` → `onekvm-distro@main` | Pin `@v0.2-preview` (or `@v0.2.0-preview`) |
| First stable (`0.2.0`) | `v0.2.0` + floating `v0.2` | Adds `0.2.0` → pinned `onekvm-distro@v0.2.0`; marks `0.2.0-preview` deprecated | Switch to `@v0.2` with `target_version: 0.2.0` |
| Patch updates (`0.2.z`) | `v0.2.1`, `v0.2.2` (moves `v0.2`) | Updates `0.2.z` distro ref; backward-compatible workflow inputs | Keep `@v0.2` (auto-receives non-breaking fixes) |
| Next kernel series (`0.3.0`) | `v0.3.0` + floating `v0.3` | Keeps `0.2.x` alongside `0.3.0` for dual-version extension matrices | Build matrix over `target_version: ["0.2.0", "0.3.0"]` or move to `@v0.3` |
| Stable `1.0.0+` | `v1.0.0`, `v1.x.y` + floating `v1` | Strictly additive inputs inside `v1`; breaking workflow changes require `v2` | Pin `@v1` + explicit `target_version` |

## Compatibility rules

1. **Workflow inputs** remain backward-compatible within a minor series during `0.x` (e.g., `v0.2.*`) and within a major series from `v1` onward.
2. **Multi-version extension builds**: Once multiple OS versions coexist in `targets.json`, a single extension repository can build `.ipk` / `.ipks` for multiple OneKVM OS versions by passing a `strategy.matrix.target_version`.
3. **Deprecation**: Before removing an older `target_version` from `targets.json`, it is marked `"status": "eol"` in at least one release notice.
