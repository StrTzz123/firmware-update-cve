#!/bin/bash
set -eu
source "$HOME/lab_runs/B08-10/out/env.sh"
{
  date -Is
  python --version
  clang --version
  qemu-system-arm --version
  curl --version
  sha256sum "$HOME"/datasets/kernels/arm_virt/{vmlinuz-6.1.0-50-armmp,modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko}
  clang --target=armv7-linux-gnueabihf -march=armv7-a -nostdlib -static -fuse-ld=lld -o "$W/module" "$OUT/module.S"
  file "$W/module"
  python "$OUT/mkinit.py"
  ls -l "$W/initrd.cpio"
  sha256sum "$W/initrd.cpio"
} > "$OUT/build.log" 2>&1
