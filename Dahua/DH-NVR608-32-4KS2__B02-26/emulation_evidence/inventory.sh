#!/bin/bash
set -e
{
 sha256sum sample.fw
 cat out/sections.txt
 file sample.fw _work/{bzImage,svr_image.gz,rootfs.gz,rootfs.img,extended_script.sh,vmlinux}
 readelf -h _work/vmlinux
 debugfs -R 'ls -l /dev' _work/rootfs.img
 cd _work/rootfs
 for f in sbin/init.sysvinit bin/bash bin/busybox usr/local/bin/{Challenge,upgraded,hwid2dev,netinit,ClusterDCS} usr/sbin/{boa,httpd,apache*,sshd}; do
    if [[ -f $f && ! -L $f ]]; then
      file "$f"; readelf -h "$f"; readelf -l "$f" | grep 'Requesting program interpreter' || true
    fi
 done
 echo '--- recorded directory tree (host extraction, no special nodes, symlinks not followed) ---'
 find . -printf '%M %12s %p %l\n' | LC_ALL=C sort -k3
} >out/layout.txt 2>&1
