#!/usr/bin/env bash
set -euo pipefail
cd "$BASE/_work/Dagger"
mkdir -p lab
cp "$BASE/out/rdinit" ./lab-init
cp "$BASE/out/observe" ./lab/observe
chmod 755 ./lab-init ./lab/observe
cp "$HOME"/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko lab/
# Ship the original links and host files as root-owned data only in the guest.
find . -print0 | cpio --null -o --owner=0:0 -H newc | gzip -1 > "$BASE/_work/initrd.cpio.gz"
