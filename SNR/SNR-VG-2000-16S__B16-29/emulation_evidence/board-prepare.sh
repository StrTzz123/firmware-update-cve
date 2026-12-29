#!/bin/bash
set -euo pipefail
cd "$LAB/_work"
k=6.1.0-50-armmp
dpkg-deb --fsys-tarfile deb/kernel.deb | tar -x -C kernel "./lib/modules/$k/kernel/fs/overlayfs/overlay.ko"
cp "kernel/lib/modules/$k/kernel/fs/overlayfs/overlay.ko" guest/kmods/
qemu-system-arm -machine "virt,highmem=off,dumpdtb=$PWD/virt.dtb" -accel tcg -cpu max -m 512M -smp 2 \
    -nodefaults -no-reboot -display none -monitor none -serial null \
    -kernel "$HOME/datasets/kernels/arm_virt/vmlinuz-$k" \
    -netdev user,id=n0,restrict=on -device virtio-net-device,netdev=n0 -device virtio-rng-device
