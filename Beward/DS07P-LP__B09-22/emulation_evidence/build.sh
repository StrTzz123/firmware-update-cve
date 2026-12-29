#!/bin/bash
set -euo pipefail
k="$HOME/datasets/kernels/arm_virt"
mkdir -p _work/guest/{proc,sys,dev,lab,bin,root,etc,run,tmp,var,mnt,usr/bin,usr/lib}
cp -a _work/rootfs/. _work/guest/
cp _work/deb/bin/busybox _work/guest/bin/
ln -sf busybox _work/guest/bin/sh
cp -a _work/deb/lib/arm-linux-gnueabi/. _work/guest/lib/
cp -a _work/deb/usr/lib/arm-linux-gnueabi/{libstdc++.so.6*,libssl.so.1.0.0,libcrypto.so.1.0.0} _work/guest/lib/
cp "$k"/modules/{virtio_mmio,virtio_console,virtio-rng,failover,net_failover,virtio_net}.ko _work/guest/lab/
install -m 755 "${1:-out/guest-init.sh}" _work/guest/lab/init
echo 'root:x:0:0:root:/root:/bin/sh' >_work/guest/etc/passwd
echo 'root:x:0:' >_work/guest/etc/group
echo '127.0.0.1 localhost lab-arm' >_work/guest/etc/hosts
chmod 1777 _work/guest/tmp
sha256sum "$k"/vmlinuz-6.1.0-50-armmp _work/guest/lab/*.ko _work/{rootfs,guest}/usr/ix3000
cd _work/guest
find . -print0 | LC_ALL=C sort -z | cpio -o --null -H newc --owner=0:0 >../guest.cpio
