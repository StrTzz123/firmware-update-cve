#!/usr/bin/env bash
set -euo pipefail
r=_work/rootfs
mkdir -p "$r/lab"
cp ~/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$r/lab/"
# Exact SquashFS bytes without the partition prefix, including the original end padding.
tail -c +2049 _work/usr.sqfs > "$r/usr/local/tmp/image.cfs"
sha256sum "$r/usr/local/tmp/image.cfs" >> out/platform.txt
(
 cd "$r"
 find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1 > ../base.cpio.gz
)
