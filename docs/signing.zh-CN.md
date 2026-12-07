# 扩展签名指南与演示

[English](signing.md) | 简体中文

OneKVM 离线扩展包（`.ipks` v2）与软件源统一要求 **ECDSA P-256（`nistp256`）OpenPGP 分离签名 + SHA-256 摘要**。

## `.ipks` v2 归档结构

`scripts/sign-ipks.py` 生成的归档与 `onekvm-extension-host` 的严格校验器保持一致：

1. `bundle.json`：清单，绑定 `format: "onekvm-ipks"`、`version: 2`、`root` 及每个 `.ipk` 文件名与小写 SHA-256 摘要。
2. `bundle.json.asc`：对 `bundle.json` 原字节的 ASCII-armored OpenPGP 分离签名（`ECDSA P-256` / `SHA-256`），必须严格排在 `packages/` 之前。
3. `packages/<name>.ipk`：包含的 IPK 文件集合。

## 1. 签名演示步骤（无需提前配置密钥）

### 本地演示

```bash
mkdir -p /tmp/ipks-demo && printf 'demo-payload' > /tmp/ipks-demo/onekvm-extension-demo_0.2.0-r0_all.ipk
python3 scripts/sign-ipks.py pack \
  --root onekvm-extension-demo \
  --output /tmp/ipks-demo/demo.ipks \
  --signing-mode demo \
  --export-public-key /tmp/ipks-demo/demo-public.asc \
  /tmp/ipks-demo/onekvm-extension-demo_0.2.0-r0_all.ipk

python3 scripts/sign-ipks.py verify \
  --bundle /tmp/ipks-demo/demo.ipks \
  --public-key /tmp/ipks-demo/demo-public.asc
```

### GitHub Actions 演示

运行内置的 **[`IPKS v2 signing demo`](../.github/workflows/signing-demo.yml)**（`Actions` → `IPKS v2 signing demo` → `Run workflow`），全程约 10 秒，会依次演示：

1. 构造最小 `.ipk` 示例包。
2. 临时生成一次性 ECDSA P-256（`nistp256`）OpenPGP 密钥。
3. 打包并签名生成 `.ipks` v2 离线包。
4. 使用导出的公钥执行验签（校验 `VALIDSIG`、ECDSA 算法 `19`、SHA-256 算法 `8` 与包摘要）。
5. 篡改载荷 1 字节并验证验签拒绝。

此外，`build-extension.yml` 默认 `signing_mode: demo`，PR 构建无需配置私钥即可产出 `.demo.ipks` 并在 Step Summary 输出验签结果。

## 2. 切换为正式发布签名

### 生成 ECDSA P-256 发布密钥

```bash
mkdir -p -m 700 /tmp/onekvm-release-gpg
gpg --batch --homedir /tmp/onekvm-release-gpg \
  --pinentry-mode loopback --passphrase '<强口令>' \
  --quick-generate-key 'OneKVM Release Feed <release@example.com>' nistp256 sign 0

# 导出公钥（放入设备信任库或文档）
gpg --batch --homedir /tmp/onekvm-release-gpg --armor --export > release-public.asc

# 导出私钥（仅存入 GitHub Actions Secrets，随后安全删除本地临时文件）
gpg --batch --homedir /tmp/onekvm-release-gpg \
  --pinentry-mode loopback --passphrase '<强口令>' \
  --armor --export-secret-keys > release-private.asc
```

### 配置 GitHub Secrets 并在发布 tag 启用 `signing_mode: release`

在仓库或组织 Secrets 中配置：

- `ONEKVM_SIGNING_PRIVATE_KEY`：`release-private.asc` 完整内容
- `ONEKVM_SIGNING_PASSPHRASE`：私钥口令（无口令可留空）

```yaml
jobs:
  release-ipks:
    uses: onekvm/onekvm-actions/.github/workflows/build-extension.yml@v0.2-preview
    with:
      target_version: 0.2.0-preview
      extension_id: tailscale
      signing_mode: release
    secrets:
      signing_private_key: ${{ secrets.ONEKVM_SIGNING_PRIVATE_KEY }}
      signing_passphrase: ${{ secrets.ONEKVM_SIGNING_PASSPHRASE }}
```

> **安全提示**：不要在来自 fork 的 `pull_request` 中暴露 `signing_private_key`。PR 保持 `signing_mode: demo`，仅在受保护的发布 tag 或 GitHub Environment 中启用 `signing_mode: release`。
