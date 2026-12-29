#!/bin/bash
set -euo pipefail
cd "$LAB"
mkdir -p _work/extra/{lab,etc}
cp ~/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko _work/extra/lab/
cp out/lab-init _work/extra/lab-init
cp out/observe _work/extra/lab/
chmod 755 _work/extra/lab-init _work/extra/lab/observe
# Show init diagnostics on the guest console. Keep the startup commands intact.
sed 's/^null::/::/' _work/rootfs/etc/inittab >_work/extra/etc/inittab
diff -u _work/rootfs/etc/inittab _work/extra/etc/inittab >out/inittab.diff || [ "$?" = 1 ]
if [[ ! -s _work/base.cpio ]]; then
  ( cd _work/rootfs; find . ! -path ./etc/inittab -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/base.cpio
fi
( cd _work/extra; find . \( -type f -o -path ./lab \) -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/extra.cpio
cat _work/base.cpio _work/extra.cpio >_work/boot.cpio
ls -l _work/*.cpio
