#!/bin/bash
set -euo pipefail
cd "$B"
K="$HOME/datasets/kernels/arm_virt"
R="$B/_work/ram"
mkdir -p "$R"/{dev,sys,proc,tmp,run,etc,root,bin,sbin,var/run,var/log,var/tmp,lib,usr/share,usr/bin,usr/sbin,modules}
cp -a _work/rootfs/mnt "$R/"
cp _work/base/bin/busybox "$R/bin/"
ln -sf busybox "$R/bin/sh"
cp -a _work/base/lib/. "$R/lib/"
cp -a _work/base/usr/lib "$R/usr/"
ln -sf arm-linux-gnueabi/libc.so.6 "$R/lib/libiconv_plug.so"
for m in virtio_mmio failover net_failover virtio_net; do cp "$K/modules/$m.ko" "$R/modules/"; done
echo '127.0.0.1 localhost' > "$R/etc/hosts"
echo 'root:x:0:0:root:/root:/bin/sh' > "$R/etc/passwd"
echo 'root:x:0:' > "$R/etc/group"
echo 'hosts: files' > "$R/etc/nsswitch.conf"
p="$R/mnt/mtd/ipc"
unzip -qo "$p/config_default.zip" -d "$R"
cp -a "$p/conf" "$p/conf.backup"
cp "$p/firmware.ini.new" "$p/firmware.ini"
cp "$p"/lib{NetLib,iniparser}.so "$R/lib/"
cp out/guest-init.sh "$R/init"
chmod 755 "$R/init"
{
  qemu-system-arm --version
  file "$K/vmlinuz-6.1.0-50-armmp" "$R/bin/busybox" "$R/lib/arm-linux-gnueabi/ld-linux.so.3"
  sha256sum "$K/vmlinuz-6.1.0-50-armmp" "$R"/modules/*.ko
  cat "$p"/{firmware.ini,web/web.ini}
  grep -iE 'ipaddr|^dhcp|port' "$p/conf/config_net.ini"
  wc -c "$p/web/index.html" "$p/web/update.html"
  readelf -Ws "$p/tmpfs/ipc_server" | grep -wE 'iconv|iconv_open|iconv_close'
  sha256sum "$p"/{run,tmpfs/ipc_server,tmpfs/onvif}
} >out/guest-info.txt
( cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1n > "$B/_work/initramfs.cpio.gz" )
sha256sum _work/initramfs.cpio.gz >> out/guest-info.txt

