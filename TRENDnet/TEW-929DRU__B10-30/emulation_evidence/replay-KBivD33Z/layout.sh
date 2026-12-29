#!/usr/bin/env bash
set -eu
{
sha256sum -c "$O/sample.sha256"
file sample.fw
7z l sample.fw
cat "$O/volumes.txt"
file _work/*.img
cd _work/rootfs
for f in bin/busybox sbin/init sbin/procd sbin/ubusd sbin/netifd sbin/rpcd usr/sbin/uhttpd usr/sbin/um_online_upgrade; do
 [ -f "$f" ] || continue
 file "$f"; readelf -h "$f"; readelf -l "$f" | grep interpreter || :
done
echo '--- Extracted tree (mode bytes path -> link) ---'
LC_ALL=C find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
} > "$O/layout.txt" 2>&1
