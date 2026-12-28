# onekvm-actions

English | [简体中文](README.zh-CN.md)

Reusable GitHub Actions workflows and signing tools for OneKVM extension and component repositories.

- Current version: **`0.2.0-preview`** (see [VERSIONING.md](VERSIONING.md) and [CHANGELOG.md](CHANGELOG.md))
- Signing guide & demo: [docs/signing.md](docs/signing.md)

## Reusable workflows

| Workflow | Purpose |
| --- | --- |
| `.github/workflows/check-extension-recipe.yml` | Fast multi-machine OE recipe parse (`bitbake -p`) and task-graph dry-run (`bitbake -n`) |
| `.github/workflows/build-extension.yml` | Build per-architecture (default), `allarch`, or per-machine `.ipk` packages, pack/sign `.ipks` v2 bundles (`demo` / `release` / `none`), and upload artifacts |
| `.github/workflows/publish-extension-release.yml` | Aggregate per-target `.ipk` / `.ipks` artifacts into a verified `release-manifest.json` + `SHA256SUMS.txt` and publish a GitHub Release on `v*` tags |
| `.github/workflows/oe-x86-integration.yml` | Run `onekvm-qemux86-64` extension or full QEMU/KVM integration tests |
| `.github/workflows/signing-demo.yml` | Standalone 10-second demonstration of ECDSA P-256 `.ipks` v2 signing, verification, and tamper rejection |

## Quick usage in an extension repository

### 1. PR & tag IPK build (with `.ipks` v2 signing)

```yaml
name: Extension CI

on:
  pull_request:
  push:
    tags: ["v*"]
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  build:
    uses: onekvm/onekvm-actions/.github/workflows/build-extension.yml@v0.2-preview
    with:
      target_version: 0.2.0-preview
      extension_id: tailscale
      # scope defaults to `arch` (4 CPU architectures: riscv64_c906, aarch64_cortex-a53,
      # arm_cortex-a7t2hf-neon-vfpv4, x86_64_generic-v3). Use `all` for allarch
      # extensions, or `machine` for MACHINE_ARCH hardware-specific extensions.
      signing_mode: ${{ startsWith(github.ref, 'refs/tags/v') && 'release' || 'demo' }}
    secrets:
      signing_private_key: ${{ secrets.ONEKVM_SIGNING_PRIVATE_KEY }}
      signing_passphrase: ${{ secrets.ONEKVM_SIGNING_PASSPHRASE }}

  release:
    if: startsWith(github.ref, 'refs/tags/v')
    needs: [build]
    permissions:
      contents: write
      actions: read
    uses: onekvm/onekvm-actions/.github/workflows/publish-extension-release.yml@v0.2-preview
    with:
      extension_id: tailscale
      target_version: 0.2.0-preview
```

### 2. Run OE x86_64 integration tests (on a KVM-enabled runner)

```yaml
jobs:
  x86-test:
    uses: onekvm/onekvm-actions/.github/workflows/oe-x86-integration.yml@v0.2-preview
    with:
      target_version: 0.2.0-preview
      mode: extension
      extension_id: tailscale
      runner_labels: '["self-hosted","Linux","X64","onekvm-oe-x86"]'
      sstate_mirrors: ${{ vars.ONEKVM_SSTATE_MIRRORS }}
```

| Input | Default | Effect |
| --- | --- | --- |
| `cache_sstate` | `true` | Restore the caller repository's `onekvm-qemux86-64` sstate cache. Save a non-empty cache on a miss, including after a failed build or test. |
| `use_prebuilt_image` | `true` | In extension mode, use the target’s prebuilt QEMU image and bundled IPKs when available. Set to `false` for an OE image build. |
| `x86_image_url`, `x86_image_sha256` | Target registry | Override the prebuilt archive URL and its SHA-256. |
| `test_package` | `false` | In extension mode, install the newly built package from a signed feed, check its version, validate the extension and remove it. Requires `extension_id`, a prebuilt image and an empty `test_command`. |
| `test_samba_release_policy` | `false` | With `test_package` and `extension_id: samba`, check that the guest resolves both IPKs, rejects the CI signature for the privileged runtime and keeps the installed package list unchanged. This does not test a release-signed installation. |
| `full_history` | `false` | Fetch all caller refs for recipes that need locked commits. Also available in `build-extension.yml`. |
| `build_image` | `true` | In extension mode with an OE rebuild, build the QEMU image and update bundle before the extension and feed metadata IPKs. Set to `false` when the test uses existing artifacts or needs only IPKs. |

In extension mode, `test_command` runs from `workspace/onekvm-distro` with `ONEKVM_MACHINE=onekvm-qemux86-64`. The prebuilt path runs on the host with `ONEKVM_PREBUILT_X86=1` and provides the extracted image and package paths in `DEPLOY_DIR_IMAGE` and `ONEKVM_PREBUILT_IPK_DIR`. `KAS_BUILD_DIR` points to the local x86 build directory in prebuilt mode and to `/work/build-qemux86-64` in rebuild mode. Self-hosted runners using the prebuilt path need QEMU, mtools, SSH, GnuPG, and zstd.

With `test_package` off, omitting `test_command` runs one guest boot and health check with a prebuilt image, or `make test x86 smoke` with an OE rebuild.

## Versioning

`onekvm-actions` aligns its version series with `onekvm-distro` (`0.2.0-preview` → `0.2.z` → `0.3.z` → `1.x.y`). See [VERSIONING.md](VERSIONING.md) for tag policy and multi-version matrix support.
