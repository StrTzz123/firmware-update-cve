#!/usr/bin/env bash
set -eu
cat out/sample.sha256 out/archive.txt out/records.log
file sample.fw _work/ap*/* _work/part-*.bin _work/ubi/*/*
printf '\n--- Root and wireless SquashFS, as stored (including device nodes) ---\n'
for v in _work/ubi/*/*-ubi_rootfs.ubifs _work/ubi/*/*-wifi_fw.ubifs; do
  echo "$v"; unsquashfs -ll "$v"
done
printf '\n--- Extracted trees (mode size name and symlink target) ---\n'
find _work/ap* _work/ubi _work/rootfs _work/wifi -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
printf '\n--- Architecture ---\n'
for v in _work/part-002a0000.bin _work/rootfs/{init,sbin/init,sbin/procd,bin/busybox,lib/libc.so,usr/sbin/{lighttpd,sxcgi,sxfirmparse}}; do
  file "$v"
  if file -b "$v"|grep -q ELF; then readelf -h "$v"; readelf -l "$v"|grep 'interpreter:' || :; fi
done
cat _work/rootfs/etc/openwrt_release
