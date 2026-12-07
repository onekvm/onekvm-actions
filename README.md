# onekvm-actions

English | [简体中文](README.zh-CN.md)

Reusable GitHub Actions workflows and signing tools for OneKVM extension and component repositories.

- Current version: **`0.2.0-preview`** (see [VERSIONING.md](VERSIONING.md) and [CHANGELOG.md](CHANGELOG.md))
- Signing guide & demo: [docs/signing.md](docs/signing.md)

## Reusable workflows

| Workflow | Purpose |
| --- | --- |
| `.github/workflows/check-extension-recipe.yml` | Fast multi-machine OE recipe parse (`bitbake -p`) and task-graph dry-run (`bitbake -n`) |
| `.github/workflows/build-extension.yml` | Build multi-machine `.ipk` packages, pack/sign `.ipks` v2 bundles (`demo` / `release` / `none`), and upload artifacts |
| `.github/workflows/oe-x86-integration.yml` | Run `onekvm-qemux86-64` extension or full QEMU/KVM integration tests |
| `.github/workflows/signing-demo.yml` | Standalone 10-second demonstration of ECDSA P-256 `.ipks` v2 signing, verification, and tamper rejection |

## Quick usage in an extension repository

### 1. PR recipe check + IPK build (with demo `.ipks` v2 signing)

```yaml
name: Extension CI

on:
  pull_request:
  push:
    branches: [main]
    tags: ["v*"]

permissions:
  contents: read

jobs:
  check:
    uses: onekvm/onekvm-actions/.github/workflows/check-extension-recipe.yml@v0.2-preview
    with:
      target_version: 0.2.0-preview
      extension_id: tailscale

  build:
    needs: check
    uses: onekvm/onekvm-actions/.github/workflows/build-extension.yml@v0.2-preview
    with:
      target_version: 0.2.0-preview
      extension_id: tailscale
      machines: '["onekvm-nanokvm","onekvm-nanokvm-pro","onekvm-nanokvm-go","onekvm-picokvm","onekvm-qemux86-64"]'
      signing_mode: ${{ startsWith(github.ref, 'refs/tags/v') && 'release' || 'demo' }}
      sstate_mirrors: ${{ vars.ONEKVM_SSTATE_MIRRORS }}
    secrets:
      signing_private_key: ${{ secrets.ONEKVM_SIGNING_PRIVATE_KEY }}
      signing_passphrase: ${{ secrets.ONEKVM_SIGNING_PASSPHRASE }}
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
| `build_image` | `true` | In extension mode, build the QEMU image and update bundle before building the extension and `onekvm-feed-metadata` IPKs. Set to `false` when the test needs only IPKs or the runner already has the required image artifacts. |

In extension mode, `test_command` runs from `workspace/onekvm-distro` with `ONEKVM_MACHINE=onekvm-qemux86-64` and `KAS_BUILD_DIR=/work/build-qemux86-64`. Omitting `test_command` runs `make test x86 smoke`, which requires the image and update bundle.

## Versioning

`onekvm-actions` aligns its version series with `onekvm-distro` (`0.2.0-preview` → `0.2.z` → `0.3.z` → `1.x.y`). See [VERSIONING.md](VERSIONING.md) for tag policy and multi-version matrix support.
