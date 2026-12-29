#!/usr/bin/env bash
set -euo pipefail
K=$HOME/datasets/kernels/arm_virt
cd "$W/rootfs"
mkdir -p lab
cp "$O"/{init,watch} lab/
chmod 755 lab/init lab/watch
cp "$K"/modules/{virtio_mmio,virtio_console,virtio-rng,failover,net_failover,virtio_net}.ko lab/
find . -print0 | sort -z | cpio -o --null -H newc --owner=0:0 >"$W/boot.cpio"
cd "$DIR"
{ qemu-system-arm --version; sha256sum "$K"/vmlinuz-6.1.0-50-armmp _work/rootfs/lab/* _work/boot.cpio; } >"$O/build.txt"
