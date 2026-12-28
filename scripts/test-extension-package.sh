#!/usr/bin/env bash
# Exercise the caller's x86 package against the signed feed in a disposable VM.
set -euo pipefail
id=${1:?extension ID required}
[[ $id =~ ^[a-z0-9][a-z0-9-]*$ ]] || exit 2
package=onekvm-extension-$id
# shellcheck source=/dev/null
source "$ONEKVM_DISTRO_DIR/scripts/x86/qemu-lib.sh"
MACHINE=onekvm-qemux86-64
export MACHINE DEPLOY_DIR="$DEPLOY_DIR_IMAGE"
image=$DEPLOY_DIR_IMAGE/onekvm-image-$MACHINE.rootfs
mkdir -p "$ONEKVM_TEST_RESULTS_DIR"
results_dir=$(mktemp -d "$ONEKVM_TEST_RESULTS_DIR/$id-XXXXXX")
disk=$results_dir/test.qcow2
feed=$(mktemp -d)
feed_pid=
stage=feed

cleanup() {
    local status=$?
    set +e
    if (( status != 0 )); then
        echo "result=FAIL stage=$stage" | tee "$results_dir/summary.txt"
        if [[ -n $qemu_pid ]]; then
            if [[ $stage == install ]]; then
                guest "opkg -V4 --noaction install $package" 2>&1 | tee "$results_dir/opkg.log"
                guest "opkg info $package; opkg status onekvm-extension-host" >"$results_dir/packages.txt" 2>&1
            fi
            guest 'journalctl -b --no-pager -n 150 -u onekvm-extension-host.service -u onekvm.service' >"$results_dir/guest.log" 2>&1
        fi
    fi
    cleanup_test
    if [[ -n $feed_pid ]]; then
        kill "$feed_pid"
        wait "$feed_pid"
    fi
    rm -rf -- "$feed" "$disk"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Short names avoid opkg cache truncation. Use image-matched kernel modules
# and metadata, but never substitute a prebuilt copy of the package under test.
shopt -s nullglob
built=$KAS_BUILD_DIR/tmp/deploy/ipk
roots=("$built"/*/"${package}_"*.ipk)
if (( ${#roots[@]} != 1 )); then
    echo "Expected one freshly built $package IPK, found ${#roots[@]}" >&2
    exit 1
fi
for file in "$ONEKVM_PREBUILT_IPK_DIR"/*/*.ipk "$built"/*/*.ipk; do
    name=${file##*/}
    name=${name%%_*}
    case "$name" in
        *-dbg|*-dev|*-src|*-doc|*-staticdev|*-ptest) continue ;;
        onekvm-kernel-module-*|onekvm-feed-metadata)
            [[ $file == "$ONEKVM_PREBUILT_IPK_DIR/"* ]] || continue ;;
    esac
    ln -sf -- "$file" "$feed/$name.ipk"
done
[[ -s $feed/onekvm-feed-metadata.ipk && $feed/$package.ipk -ef ${roots[0]} ]]
make_opkg_index "$feed"
sign_test_feed "$feed"
cp "$feed/Packages" "$results_dir/Packages"
version=$(awk -v pkg="$package" '$1=="Package:" {match_pkg=($2==pkg)} match_pkg && $1=="Version:" {print $2}' "$feed/Packages")
[[ -n $version ]]
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$feed" >"$results_dir/feed.log" 2>&1 &
feed_pid=$!

stage=boot
prepare_test_image "$image.wic.qcow2" "$disk"
start_qemu "$disk" "$image.qemuboot.conf" "$results_dir/qemu.log"
wait_for_healthy_slot '' 900
kill -0 "$feed_pid"
install_test_feed_trust

stage=install
guest "sh -s -- $package" <<'SH' 2>&1 | tee "$results_dir/install.log"
set -eu
grep -qx 'option check_signature 1' /etc/opkg/opkg.conf
printf '%s\n' 'src/gz onekvm-metadata http://10.0.2.2:8080' \
    'src/gz onekvm-extensions http://10.0.2.2:8080' >/etc/opkg/onekvm-feed.conf
rm -f /data/pkg-state/opkg/lists/* /run/onekvm/opkg-update.json
onekvm-extension install "$1" </dev/null
SH
stage=validate
guest "opkg status $package" | tee "$results_dir/status.txt"
grep -Fx "Version: $version" "$results_dir/status.txt"
grep -Eq '^Status: .* installed$' "$results_dir/status.txt"
guest "onekvm-extension validate $id"
stage=remove
guest "onekvm-extension remove $package"
guest 'opkg list-installed' >"$results_dir/installed-after.txt"
if grep -Fq "$package - " "$results_dir/installed-after.txt"; then
    echo "$package is still installed" >&2
    exit 1
fi
echo "result=PASS package=$package version=$version" | tee "$results_dir/summary.txt"
