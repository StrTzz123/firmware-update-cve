#!/usr/bin/env bash
set -eu -o pipefail
K="$HOME/datasets/kernels/arm_virt"
R=_work/guest
L=_work/libs
test "$R" = _work/guest && rm -rf -- "$R"
mkdir -p "$R"/{bin,dev,proc,sys,lib/modules,etc,sbin,usr/bin,usr/sbin,usr/lib,tmp,run,root,var/run,var/log,lab}
cp -a _work/rootfs/mnt "$R/"
cp "$L/bin/busybox" "$R/bin/"
ln -s busybox "$R/bin/sh"
cp "$L"/lib/arm-linux-gnueabi/{ld-linux.so.3,libc.so.6,libm.so.6,libpthread.so.0,libdl.so.2,libgcc_s.so.1,librt.so.1,libresolv.so.2,libnss_files.so.2,libnss_dns.so.2} "$R/lib/"
cp "$L"/usr/lib/arm-linux-gnueabi/lib{ssl,crypto}.so.1.0.0 "$R/lib/"
cp "$K"/modules/{failover,net_failover,virtio_mmio,virtio_net}.ko "$R/lib/modules/"
cp "$R"/mnt/mtd/ipc/{libiniparser.so,libNetLib.so} "$R/lib/"
cp "$R"/mnt/mtd/ipc/firmware.ini.new "$R"/mnt/mtd/ipc/firmware.ini
chmod 755 "$R"/mnt/mtd/ipc/tmpfs/{ipc_server,onvif}
echo '127.0.0.1 localhost' >"$R/etc/hosts"
echo 'root:x:0:0:root:/root:/bin/sh' >"$R/etc/passwd"
echo 'root:x:0:' >"$R/etc/group"
sed -e 's/\\+/+/g' -e 's/\\\*/\*/g' "$R/mnt/mtd/ipc/run" >"$R/lab/run-ash"
cp "$L/usr/bin/strace" "$R/lab/"
cp out/guest-init.sh "$R/init"
chmod 755 "$R/init"
sha256sum "$K"/vmlinuz-6.1.0-50-armmp "$R"/lib/modules/*.ko "$R"/mnt/mtd/ipc/{run,tmpfs/ipc_server,tmpfs/onvif}
(cd "$R"; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1n) > _work/rootfs.cpio.gz
sha256sum _work/rootfs.cpio.gz
