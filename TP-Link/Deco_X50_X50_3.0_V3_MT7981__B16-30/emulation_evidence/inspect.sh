#!/usr/bin/env bash
set -eu
cd "$B"
sq=("$W"/images/ubi.aligned/*rootfs.ubifs)
{ cat "$O/binwalk.txt" "$O/inner.txt" "$O/ubi-aligned.txt"
file "$W"/images/ubi.aligned/*
sha256sum sample.fw "$W"/zip/*/*.bin "$W"/images/ubi.aligned/*
( cd "$W/rootfs"
for f in bin/busybox sbin/init sbin/procd sbin/ubusd sbin/netifd usr/sbin/uhttpd usr/bin/lua lib/libc.so; do
 echo "===== $f ====="
 file "$f"
 if test -f "$f" && ! test -L "$f"; then readelf -h "$f"; fi
done
echo "===== extracted tree ====="
find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3 )
echo '===== squashfs directory (including device nodes) ====='
unsquashfs -ll "${sq[0]}"
} >"$O/layout.txt" 2>&1
