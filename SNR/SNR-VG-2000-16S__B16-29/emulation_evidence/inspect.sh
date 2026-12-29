#!/bin/bash
set -euo pipefail
cd "$LAB"
{
  date -u; hostname; uname -srmo
  qemu-system-arm --version; curl -q --version | head -n 1; clang --version | head -n 2
  echo "kernel and sample"
  sha256sum sample.fw emu_boot_probe.py "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp" "$HOME"/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko
  if test -f _work/deb/InRelease; then
    echo 'Debian bookworm main armhf Packages.xz hash from InRelease via HTTPS'
    awk 'length($1)==64 && $3=="main/binary-armhf/Packages.xz" {print}' _work/deb/InRelease
    sha256sum _work/deb/Packages.xz
  fi
  echo 'layout counts'
  echo "web regular files: $(tar tvf _work/web.bin | grep -c '^-')"
  echo "web total entries: $(tar tf _work/web.bin | wc -l)"
  echo "inner tar entries: $(tar tf _work/inner.tar | wc -l)"
  head -4 _work/outer/package | tail -2
  grep -iE 'name="(http[s]?_?port|web_?port|http[s]?portnum)"' _work/rootfs/config_default
  grep -anE '^start_(app|web)|^ *(/tmp/app |[$]UNZIPAPP |gunzip /tmp/app|tar -zxf /tmp/web|chmod \+x /tmp/app)' _work/rootfs/startapp
} > out/environment.txt
