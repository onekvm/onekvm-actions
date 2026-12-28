# onekvm-actions

[English](README.md) | 简体中文

面向 OneKVM 扩展与系统组件仓库的可复用 GitHub Actions 工作流与签名工具。

- 当前版本：**`0.2.0-preview`**（版本规划见 [VERSIONING.zh-CN.md](VERSIONING.zh-CN.md)，变更见 [CHANGELOG.md](CHANGELOG.md)）
- 签名指南与演示：[docs/signing.zh-CN.md](docs/signing.zh-CN.md)

## 可复用工作流

| 工作流 | 用途 |
| --- | --- |
| `.github/workflows/check-extension-recipe.yml` | 多机型快速配方解析（`bitbake -p`）与任务依赖图干跑（`bitbake -n`） |
| `.github/workflows/build-extension.yml` | 按 CPU 架构（默认）、`allarch` 或机型构建 `.ipk`，打包并签名校验 `.ipks` v2（支持 `demo` / `release` / `none`）并上传产物 |
| `.github/workflows/publish-extension-release.yml` | 汇总各架构 `.ipk` / `.ipks` 产物，生成经校验的 `release-manifest.json` 与 `SHA256SUMS.txt` 并在 `v*` tag 自动发布 GitHub Release |
| `.github/workflows/oe-x86-integration.yml` | 运行 `onekvm-qemux86-64` 扩展或完整 QEMU/KVM 集成测试 |
| `.github/workflows/signing-demo.yml` | 独立 10 秒演示：ECDSA P-256 `.ipks` v2 签名、验签与载荷篡改拦截 |

## 在扩展仓库中快速使用

### 1. PR 与版本标签 IPK 构建与 `.ipks` v2 签名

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
      # scope 默认为 `arch`（4 个 CPU 架构：riscv64_c906、aarch64_cortex-a53、
      # arm_cortex-a7t2hf-neon-vfpv4、x86_64_generic-v3）。纯 allarch 扩展可用 `all`，
      # 声明了 MACHINE_ARCH 的机型专属扩展使用 `machine`。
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
| `use_prebuilt_image` | `true` | 扩展模式优先使用目标版本的预构建 QEMU 镜像及随附 IPK。设为 `false` 可使用 OE 构建镜像。 |
| `x86_image_url`、`x86_image_sha256` | 目标版本配置 | 覆盖预构建压缩包的 URL 和 SHA-256。 |
| `test_package` | `false` | 扩展模式下从签名源安装新构建的包，核对版本、验证扩展并卸载。需要指定 `extension_id`、使用预构建镜像并留空 `test_command`。 |
| `test_samba_release_policy` | `false` | 配合 `test_package` 和 `extension_id: samba`，检查虚拟机能解析两个 IPK 的依赖、拒绝临时签名的特权运行包，并保持已安装包列表不变。此项不验证正式签名安装。 |
| `full_history` | `false` | 获取调用仓库的完整历史，供需要固定提交的配方使用。`build-extension.yml` 也支持此选项。 |
| `build_image` | `true` | 扩展模式使用 OE 重建时，先构建 QEMU 镜像和更新包，再构建扩展和 feed 元数据的 IPK。测试使用已有产物或只需 IPK 时，可设为 `false`。 |

扩展模式下，`test_command` 在 `workspace/onekvm-distro` 中运行，`ONEKVM_MACHINE=onekvm-qemux86-64`。预构建模式在宿主机运行，设置 `ONEKVM_PREBUILT_X86=1`，并通过 `DEPLOY_DIR_IMAGE` 和 `ONEKVM_PREBUILT_IPK_DIR` 提供解压后的镜像和包路径。`KAS_BUILD_DIR` 在预构建模式下指向本地 x86 构建目录，在重建模式下为 `/work/build-qemux86-64`。自托管 runner 使用预构建模式需安装 QEMU、mtools、SSH、GnuPG 和 zstd。

关闭 `test_package` 且省略 `test_command` 时，预构建模式执行一次虚拟机启动和健康检查，OE 重建模式运行 `make test x86 smoke`。

## 版本管理

`onekvm-actions` 的版本系列与 `onekvm-distro` 保持对齐（`0.2.0-preview` → `0.2.z` → `0.3.z` → `1.x.y`），详见 [VERSIONING.zh-CN.md](VERSIONING.zh-CN.md)。
