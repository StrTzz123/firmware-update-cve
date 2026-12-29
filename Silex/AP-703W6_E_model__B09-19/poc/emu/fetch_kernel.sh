#!/usr/bin/env bash
# Fetch the Debian bookworm arm64 netboot kernel + initrd (verified against SHA256SUMS) and
# pull the pieces the lab initramfs needs out of the initrd. Same sources as the Codex pass.
# usage: bash fetch_kernel.sh <workdir>
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W=$1
mkdir -p "$W/debian" "$W/initrd"
mirror=https://deb.debian.org/debian/dists/bookworm/main/installer-arm64/current/images
pushd "$W/debian" >/dev/null
for item in SHA256SUMS netboot/debian-installer/arm64/{linux,initrd.gz}; do
  [ -s "${item##*/}" ] || curl -q -fLsS --retry 2 --connect-timeout 10 --max-time 300 "$mirror/$item" -o "${item##*/}"
done
grep -E ' (\./)?netboot/debian-installer/arm64/(initrd.gz|linux)$' SHA256SUMS | sed -E 's# .*/#  #' > current.sha256
test "$(wc -l <current.sha256)" = 2
sha256sum -c current.sha256
popd >/dev/null
(cd "$W/initrd"; gzip -cd ../debian/initrd.gz | cpio -idm --quiet --no-absolute-filenames --no-preserve-owner \
    'lib/modules/*' 'usr/lib/modules/*' 'bin/busybox' 'usr/bin/busybox' 'lib/aarch64-linux-gnu/*' \
    'lib/ld-linux-aarch64.so.1' 'usr/lib/aarch64-linux-gnu/*' 'usr/lib/ld-linux-aarch64.so.1')
echo "--- modules of interest present in the Debian initrd:"
find "$W/initrd" -name '*.ko' | sed 's#.*/kernel/##' | grep -E '(^|/)(mtd|ubi|mtdblock|mtdram|physmap|cfi_cmdset_0002|cfi_cmdset_0001|cfi_util|map_rom|virtio_mmio|virtio_console|virtio-rng|failover|net_failover|virtio_net|llc|stp|bridge|mrp|garp|8021q)\.ko$' | sort
