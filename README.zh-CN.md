# onekvm-actions

[English](README.md) | 简体中文

面向 OneKVM 扩展与系统组件仓库的可复用 GitHub Actions 工作流与签名工具。

- 当前版本：**`0.2.0-preview`**（版本规划见 [VERSIONING.zh-CN.md](VERSIONING.zh-CN.md)，变更见 [CHANGELOG.md](CHANGELOG.md)）
- 签名指南与演示：[docs/signing.zh-CN.md](docs/signing.zh-CN.md)

## 可复用工作流

| 工作流 | 用途 |
| --- | --- |
| `.github/workflows/check-extension-recipe.yml` | 多机型快速配方解析（`bitbake -p`）与任务依赖图干跑（`bitbake -n`） |
| `.github/workflows/build-extension.yml` | 多机型构建 `.ipk`、打包并签名校验 `.ipks` v2（支持 `demo` / `release` / `none`）并上传产物 |
| `.github/workflows/oe-x86-integration.yml` | 运行 `onekvm-qemux86-64` 扩展或完整 QEMU/KVM 集成测试 |
| `.github/workflows/signing-demo.yml` | 独立 10 秒演示：ECDSA P-256 `.ipks` v2 签名、验签与载荷篡改拦截 |

## 在扩展仓库中快速使用

### 1. PR 配方检查 + 多机型 IPK 构建与 `.ipks` v2 签名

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

### 2. 运行 OE x86_64 集成测试（需要支持 `/dev/kvm` 的 runner）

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

| 输入 | 默认值 | 作用 |
| --- | --- | --- |
| `cache_sstate` | `true` | 恢复调用方仓库的 `onekvm-qemux86-64` sstate 缓存。缓存未命中时，只要缓存非空就保存，即使构建或测试失败。 |
| `build_image` | `true` | 扩展模式先构建 QEMU 镜像和更新包，再构建扩展和 `onekvm-feed-metadata` 的 IPK。测试只需 IPK 或 runner 已有测试所需的镜像产物时，可设为 `false`。 |

扩展模式下，`test_command` 在 `workspace/onekvm-distro` 中运行，环境变量为 `ONEKVM_MACHINE=onekvm-qemux86-64` 和 `KAS_BUILD_DIR=/work/build-qemux86-64`。省略 `test_command` 将运行 `make test x86 smoke`，需要镜像和更新包。

## 版本管理

`onekvm-actions` 的版本系列与 `onekvm-distro` 保持对齐（`0.2.0-preview` → `0.2.z` → `0.3.z` → `1.x.y`），详见 [VERSIONING.zh-CN.md](VERSIONING.zh-CN.md)。
