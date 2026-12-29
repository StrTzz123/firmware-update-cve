#!/usr/bin/env bash
set -eu
mkdir -p _work/debian _work/initrd
mirror=https://deb.debian.org/debian/dists/bookworm/main/installer-arm64/current/images
pushd _work/debian
for item in SHA256SUMS netboot/debian-installer/arm64/{linux,initrd.gz}; do
  curl -q -fLsS --retry 2 --connect-timeout 10 --max-time 180 "$mirror/$item" -o "${item##*/}"
done
grep -E ' (\./)?netboot/debian-installer/arm64/(initrd.gz|linux)$' SHA256SUMS | sed -E 's# .*/#  #' > current.sha256
test "$(wc -l <current.sha256)" = 2
sha256sum -c current.sha256
file linux initrd.gz
popd
(cd _work/initrd; gzip -cd ../debian/initrd.gz | cpio -idm --no-absolute-filenames --no-preserve-owner 'lib/modules/*' 'usr/lib/modules/*' 'bin/busybox' 'usr/bin/busybox' 'lib/aarch64-linux-gnu/*' 'lib/ld-linux-aarch64.so.1' 'usr/lib/aarch64-linux-gnu/*' 'usr/lib/ld-linux-aarch64.so.1')
