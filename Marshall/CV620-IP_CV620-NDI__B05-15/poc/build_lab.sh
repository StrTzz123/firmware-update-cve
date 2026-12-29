#!/usr/bin/env bash
# build_lab.sh - build the two lab helpers for the ARM (EABI) guest with clang/lld
# (freestanding, no vendor or host library code) and copy the kernel modules of the
# Debian armmp kernel that the VM needs for virtio-mmio / virtio-net.
# usage: build_lab.sh <out-dir>
set -euo pipefail
OUT="$1"; P="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT"
clang --target=armv7-linux-gnueabi -mcpu=cortex-a15 -marm -nostdlib -static -fuse-ld=lld -O1 -fno-builtin \
      -Wall -o "$OUT/launch" "$P/launch.c"
clang --target=armv7-linux-gnueabi -mcpu=cortex-a15 -marm -nostdlib -shared -fPIC -fuse-ld=lld -O1 -fno-builtin \
      -Wall -Wl,-soname,libmtdshim.so -o "$OUT/mtdshim.so" "$P/mtdshim.c"
clang --target=armv7-linux-gnueabi -mcpu=cortex-a15 -marm -nostdlib -static -fuse-ld=lld -O1 -fno-builtin \
      -Wall -o "$OUT/svcstandin" "$P/svcstandin.c"
for m in virtio_mmio failover net_failover virtio_net; do
    cp "$HOME/datasets/kernels/arm_virt/modules/$m.ko" "$OUT/"
done
file "$OUT/launch" "$OUT/mtdshim.so" | sed 's/, EABI5 version 1 (SYSV)//'
