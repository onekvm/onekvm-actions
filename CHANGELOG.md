# Changelog

All notable changes to `onekvm-actions` are documented here.

## 0.2.0-preview

- Initial reusable workflows targeting OneKVM OS `0.2.0-preview`:
  - `check-extension-recipe.yml`: multi-machine recipe parse (`bitbake -p`) and task-graph dry-run (`bitbake -n`) for extension repositories.
  - `build-extension.yml`: multi-machine `.ipk` packaging with `ONEKVM_SSTATE_MIRRORS` and free-tier Actions cache support.
  - `oe-x86-integration.yml`: `onekvm-qemux86-64` extension and full x86 QEMU/KVM integration testing.
- Added `targets.json` and `scripts/resolve-target.py` to manage target OS versions, distro refs, and ABI-aligned release series.
