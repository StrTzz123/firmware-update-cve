#!/bin/bash
set -eu
{
  date -Is
  hostname
  uname -srmo
  pwd
  for t in binwalk tar file readelf qemu-system-arm curl ss go; do command -v "$t"; done
  "$PY" --version
  qemu-system-arm --version
  curl --version | head -1
  tar --version | head -1
  file --version | head -1
  readelf --version | head -1
  go version
  cat "$W/rootfs/etc/release-info"
  cd "$HOME/datasets/kernels/arm_virt"
  sha256sum vmlinuz-6.1.0-50-armmp config-6.1.0-50-armmp modules/{virtio_mmio,failover,net_failover,virtio_net,virtio_console,virtio-rng}.ko
  cd "$B"
  sha256sum sample.fw emu_boot_probe.py "$W/rootfs/boot/kernel.bin" "$W/rootfs/boot/am335x-hw26-prod1.dtb"
} >"$O/tools.txt"
