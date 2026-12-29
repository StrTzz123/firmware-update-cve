#!/bin/bash
set -euo pipefail
sha256sum sample.fw > "$O/sample.sha256"
pgrep -a qemu-system | cut -c1-60 >"$O/qemu-before.txt" || :
gzip -dc sample.fw > "$W/layer"
tar --no-same-owner -xf "$W/layer" -C "$W"
tail -c +65 "$W/image/smg500_initrd" | gzip -dc > "$W/ramdisk"
mkdir -p "$W"/{rootfs,apps}
for i in fs fs_upd; do
  gzip -dc "$W/image/smg500_$i" > "$W/$i"
  tar --no-same-owner -xf "$W/$i" -C "$W/apps"
done
debugfs -R "rdump / $W/rootfs" "$W/ramdisk" >"$O/rdump.log" 2>&1
{
  date -u; cat "$O/sample.sha256"
  file sample.fw _work/layer _work/image/* _work/{ramdisk,fs,fs_upd}
  cat _work/image/{version,buildinfo}
  strings _work/image/smg500_kernel | grep 'Linux version ' || :
  tar -tvf _work/layer
  debugfs -R stats _work/ramdisk
  debugfs -R 'ls -l /dev' _work/ramdisk
  echo '=== ELF ==='
  for i in _work/rootfs/{bin/busybox,sbin/init} _work/apps/fs/{webspp,mgapp,networkd,msgcore,sysmon,libwebs.so,update_dhcp}; do
    file "$i"
    if [ ! -L "$i" ]; then readelf -h "$i"; fi
  done
  echo '=== ext2 rdump (nonprivileged) ==='
  find _work/rootfs -printf '%M %s %p %l\n' | sort
  for i in _work/fs _work/fs_upd _work/apps/fs/app.tar; do
    echo "=== $i ==="
    file "$i"
    tar -tvf "$i" || :
  done
} > "$O/layout.txt" 2>&1

