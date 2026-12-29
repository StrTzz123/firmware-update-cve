#!/usr/bin/env bash
set -eu
F=_work/FW-2A45_B093_Series_FW_REV_D/b093-4.12.3.flash
{
date -Is; uname -msr; sha256sum sample.fw "$F" _work/abs.sqfs
unzip -l sample.fw; file sample.fw "$F"; binwalk "$F"
echo '== flash header and id_table_start =='
od -Ax -tx1z -N 112 "$F"; od -Ax -tx1z -j $((0x1065f50)) -N 48 "$F"
echo '== relocated superblock on working copy =='
unsquashfs -s _work/abs.sqfs
dd if="$F" of=_work/board.dtb iflag=skip_bytes,count_bytes skip=19361360 count=12313 status=none
file _work/board.dtb; strings _work/board.dtb | head -18
cd _work/rootfs
cat etc/version etc/inittab
for name in bin/init bin/busybox sbin/cherokee sbin/cherokee-worker home/httpd/cgi-bin/index.cgi bin/wsapi.cgi bin/netflash bin/config bin/inetd; do
    file "$name"; if file -b "$name" | grep -q ELF; then readelf -h "$name"; readelf -A "$name" | head -25; fi
done
echo '== rootfs list (no symlink traversal) =='
find . -path ./lab -prune -o -printf '%M %10s %p %l\n' | sort -k3
} >"$O/layout.txt" 2>&1
