#!/usr/bin/env bash
. "$HOME/lab_runs/B16-11/out/env.sh"
{
date -u
cat "$O/checksums.before"
7z l sample.fw
cd "$W"
7z l unpack/*.bin
cat parts/InstallDesc
file parts/*.img fs/*.cramfs
cat "$O/parts.log"
echo 'CramFS romfs -> /, user -> /usr, web -> /mnt/web, custom -> /mnt/custom, logo -> /mnt/logo'
echo 'runtime-files/Sofia -> /var/Sofia via rcS, runtime-files/modules -> /var/modules via /usr/etc/loadmod'
for f in runtime-files/Sofia rootfs/bin/busybox rootfs/bin/dvrbox rootfs/sbin/udevd rootfs/usr/etc/pppd runtime-files/modules/hi3520D_sys.ko; do
  echo "=== $f ==="
  file "$f"
  sha256sum "$f"
  readelf -h "$f"
  readelf -A "$f"
done
file -L rootfs/sbin/init rootfs/bin/dvrHelper rootfs/boot/zImage.img
strings runtime-files/modules/hi3520D_sys.ko | grep '^vermagic='
echo '=== inittab, dnode, rcS, loadmod ==='
grep -Ev '^(#|$)' rootfs/etc/inittab
cat rootfs/etc/init.d/{dnode,rcS} rootfs/usr/etc/loadmod
echo '=== special nodes in CramFS (major,minor), added only in initramfs ==='
cat nodes.json; echo
echo '=== extracted and staged files including covered mount points ==='
find rootfs runtime-files under-* -printf '%M %10s %p %l\n' | LC_ALL=C sort -k3
} > "$O/layout.txt" 2>&1
