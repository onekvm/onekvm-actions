# 版本规范与演进计划

[English](VERSIONING.md) | 简体中文

`onekvm-actions` 的版本号与 OneKVM OS（`onekvm-distro`）的系统/内核 ABI 系列对齐，
让扩展与组件仓库既能固定可复现的 CI 流水线，也能平滑跨版本升级。

## 当前版本

- 当前版本：**`0.2.0-preview`**（固定 tag `v0.2.0-preview`，浮动通道 tag `v0.2-preview`）
- 对应目标系统：`0.2.0`（`preview` 通道，指向 `onekvm/onekvm-distro@main`）

## 与 `onekvm-distro` 的版本对应关系

`onekvm-distro` 首个正式发布后采用 `x.y.z` 版本规则：

- 改动内核（源码、补丁、配置或构建输入）递增 **`y`** 并将 **`z` 归零**。
- 仅用户态更新递增 **`z`**（内核 ABI 与软件源目录不变）。

`onekvm-actions` 通过两层机制承接：

| 层级 | 示例 | 语义 |
| --- | --- | --- |
| 不可变精确 tag | `v0.2.0-preview`、`v0.2.0`、`v0.2.1`、`v0.3.0`、`v1.0.0` | 发布后永不移动，保证可复现 |
| 浮动系列 tag | `v0.2-preview`、`v0.2`、`v0.3`、`v1` | 在兼容的工作流接口和同系列 ABI 内快进更新 |
| `targets.json`（`target_version` 输入） | `"0.2.0-preview"`、后续 `"0.2.0"`、`"0.3.0"` | 将目标系统版本映射到固定的 `distro_ref`、`release_channel`、默认机型及可选 `sstate_mirrors` |

## 未来版本计划

| 阶段 | `onekvm-actions` tag | `targets.json` 维护 | 调用方建议 |
| --- | --- | --- | --- |
| 预览期（当前） | `v0.2.0-preview` + 浮动 `v0.2-preview` | `0.2.0-preview` → `onekvm-distro@main` | 使用 `@v0.2-preview`（或锁定 `@v0.2.0-preview`） |
| 首个正式版（`0.2.0`） | `v0.2.0` + 浮动 `v0.2` | 新增 `0.2.0` → 固定 `onekvm-distro@v0.2.0`；`0.2.0-preview` 标为弃用 | 切换到 `@v0.2` + `target_version: 0.2.0` |
| 补丁更新（`0.2.z`） | `v0.2.1`、`v0.2.2`（同步移动 `v0.2`） | 更新 `0.2.z` 对应 distro ref；保持输入参数向后兼容 | 继续用 `@v0.2` 自动获取兼容修复 |
| 新内核系列（`0.3.0`） | `v0.3.0` + 浮动 `v0.3` | 同时保留 `0.2.x` 与 `0.3.0`，支持多版本并行打包 | 用 `strategy.matrix.target_version` 同时构建双版本，或切到 `@v0.3` |
| 稳定大版本（`1.0.0+`） | `v1.0.0`、`v1.x.y` + 浮动 `v1` | `v1` 内仅做向后兼容扩展；破坏性参数变更升 `v2` | 使用 `@v1` 并显式传入 `target_version` |

## 兼容性原则

1. **输入参数兼容**：`0.x` 阶段在同次版本（如 `v0.2.*`）内保持兼容；`1.0.0` 后在同主版本（`v1`）内保持兼容。
2. **多目标版本构建**：`targets.json` 支持同时维护多个在支持周期内的系统版本，扩展仓库可通过矩阵同时为旧版与新版系统出包。
3. **退场机制**：移除旧 `target_version` 前，至少提前一个版本标记 `"status": "eol"`。
