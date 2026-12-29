#!/bin/bash
# build_initrd.sh <work_dir> -- newc initramfs = unmodified vendor rootfs tree + lab extras appended.
set -euo pipefail
W="$1"
export PATH="$HOME/.conda/envs/iotverify/bin:$PATH"
R="$W/rootfs"
test -d "$R" && test -d "$W/extra"
test ! -e "$R/init" && test ! -e "$R/lab" && test ! -e "$R/etc/rc.d/S99zz-lab" && test ! -e "$R/etc/fw_env.config"
(
  cd "$R"
  find . -print0 | LC_ALL=C sort -z | cpio --null --owner=0:0 -o -H newc 2>/dev/null
  cd "$W/extra"
  find . -print0 | LC_ALL=C sort -z | cpio --null --owner=0:0 -o -H newc 2>/dev/null
) | gzip -1 -n > "$W/initrd.cpio.gz"
ls -la "$W/initrd.cpio.gz"
sha256sum "$W/initrd.cpio.gz"
