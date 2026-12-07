# Extension Signing Guide and Demo

English | [简体中文](signing.zh-CN.md)

OneKVM offline extension bundles (`.ipks` v2) and package feeds require **ECDSA P-256 (`nistp256`) OpenPGP detached signatures with SHA-256 digests**.

## `.ipks` v2 archive layout

`scripts/sign-ipks.py` generates archives matching `onekvm-extension-host`'s strict verifier:

1. `bundle.json` — manifest binding `format: "onekvm-ipks"`, `version: 2`, `root`, and each `.ipk` filename with its lowercase SHA-256 digest.
2. `bundle.json.asc` — ASCII-armored OpenPGP detached signature (`ECDSA P-256` / `SHA-256`) over the raw bytes of `bundle.json`, placed strictly before `packages/`.
3. `packages/<name>.ipk` — the bundled IPK files.

## 1. Run the signing demo (no secrets required)

### Locally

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

### In GitHub Actions

Run the built-in **[`IPKS v2 signing demo`](../.github/workflows/signing-demo.yml)** workflow (`Actions` → `IPKS v2 signing demo` → `Run workflow`). It:

1. Builds a minimal `.ipk` fixture.
2. Generates an ephemeral ECDSA P-256 OpenPGP key.
3. Packs and signs a `.ipks` v2 bundle.
4. Verifies the signature (`VALIDSIG`, ECDSA algo `19`, SHA-256 algo `8`) and payload digests.
5. Tampers with a payload byte and confirms verification rejects it.

`build-extension.yml` also defaults to `signing_mode: demo`, producing `.demo.ipks` artifacts and a verification summary on every PR without requiring secrets.

## 2. Configure release signing

### Generate an ECDSA P-256 release key

```bash
mkdir -p -m 700 /tmp/onekvm-release-gpg
gpg --batch --homedir /tmp/onekvm-release-gpg \
  --pinentry-mode loopback --passphrase '<strong-passphrase>' \
  --quick-generate-key 'OneKVM Release Feed <release@example.com>' nistp256 sign 0

# Export public key (distribute to device trust store / docs)
gpg --batch --homedir /tmp/onekvm-release-gpg --armor --export > release-public.asc

# Export private key (store ONLY in GitHub Actions Secrets, then securely delete locally)
gpg --batch --homedir /tmp/onekvm-release-gpg \
  --pinentry-mode loopback --passphrase '<strong-passphrase>' \
  --armor --export-secret-keys > release-private.asc
```

### Store in GitHub Secrets and call `build-extension.yml`

Add repository or organization secrets:

- `ONEKVM_SIGNING_PRIVATE_KEY`: full contents of `release-private.asc`
- `ONEKVM_SIGNING_PASSPHRASE`: passphrase (omit if the key has no passphrase)

Then enable `signing_mode: release` on release tags:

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

> **Security note**: Never expose `signing_private_key` to untrusted `pull_request` runs from forks. Keep `signing_mode: demo` on PRs and use `signing_mode: release` only on protected release tags or environments.
