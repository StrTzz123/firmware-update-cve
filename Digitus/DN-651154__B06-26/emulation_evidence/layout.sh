#!/bin/bash
set -euo pipefail
mkdir "$w/rootfs"
# The archive lists regular files, symlinks and directories only.
(cd "$w/rootfs" && cpio --quiet --no-absolute-filenames --no-preserve-owner -idm < "$w/initramfs.cpio") >"$out/cpio-extract.log" 2>&1
{
file sample.fw "$w/initramfs.cpio"
sha256sum sample.fw "$w/linux.bin" "$w/initramfs.cpio"
cat "$out/header.txt" "$out/binwalk.txt" "$out/binwalk-kernel.txt"
cd "$w/rootfs"
for f in bin/busybox runos/bin/runos_init runos/bin/mono runos/bin/httpd runos/bin/runos_upgrade lib/modules/3.18.24/kernel/drivers/net/switch/rtk/rtk.ko; do
  echo "====== $f ======"
  file "$f"
  readelf -h "$f"
  readelf -d "$f" | grep NEEDED || :
done
echo '====== extracted rootfs (mode, bytes, path, link target) ======'
find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
} > "$out/layout.txt" 2>&1
