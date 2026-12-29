#!/bin/bash
set -eu
python out/fit.py > out/fit.txt
gzip -dc _work/kernel@1 > _work/Image
{
sha256sum sample.fw
cat out/fit.txt
md5sum _work/*@1
file sample.fw _work/*@1 _work/Image
strings _work/Image | grep -m1 '^Linux version '
strings _work/fdt@1 | head -n 12
unsquashfs -s _work/ramdisk@1
} >out/layout.txt
unsquashfs -processors 4 -no-progress -no-xattrs -d _work/rootfs _work/ramdisk@1 >out/unsquashfs.log 2>&1 || { code=$?; echo "unsquashfs exit=$code" >>out/unsquashfs.log; [ "$code" = 2 ]; }
{
echo '=== Programs and init links ==='
cd _work/rootfs
ls -l init sbin/init bin/sh
for x in bin/busybox lib/systemd/systemd usr/bin/perleinit usr/bin/prodinit usr/bin/mini_httpd; do
  if [[ -f $x ]]; then file "$x"; readelf -h "$x" || true; fi
done
echo '=== Complete source listing, including special files ==='
unsquashfs -ll ../ramdisk@1
echo '=== Extracted paths relative to rootfs ==='
LC_ALL=C find . -printf '%y %m %s %p %l\n' | LC_ALL=C sort
} >>out/layout.txt
