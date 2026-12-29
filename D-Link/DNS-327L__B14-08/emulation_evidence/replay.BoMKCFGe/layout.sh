#!/usr/bin/env bash
set -eu
r=_work/rootfs
rmdir "$r/usr/local/modules"
mv _work/sq "$r/usr/local/modules"
cp -a _work/defaults/default/. "$r/usr/local/config/"
{
echo '== ext2 archive incl. original device entries =='
7z l _work/ramdisk
echo '== default tar =='
tar -tvf _work/extra
echo '== rootfs (ext2 + SquashFS at /usr/local/modules + factory defaults at /usr/local/config) =='
cd "$r"
find . -printf '%M %10s %p %l\n' | LC_ALL=C sort -k3
for f in linuxrc sbin/init bin/busybox lib/ld-2.15.so usr/sbin/chk_image usr/local/modules/{sbin/lighttpd,sbin/lighttpd-angel,sbin/xmldb,bin/php-cgi,usrsbin/system_daemon,usrsbin/upload_firmware,cgi/login_mgr.cgi,cgi/system_mgr.cgi,bin/netstat}; do
  echo "== $f =="; file "$f"; file -L "$f"; readelf -h "$f" || :; readelf -A "$f" | grep -E 'CPU_arch|ABI_VFP' || :
done
} >> "$LAB/out/layout.txt" 2>&1
