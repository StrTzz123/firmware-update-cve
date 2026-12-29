#!/usr/bin/env bash
set -eu
printf '\n--- FIT identification and firmware release ---\n'
strings -n 7 _work/ubi/*/*-kernel.ubifs | grep -E '^ARM64 OpenWrt |^qcom,ipq807x$' | LC_ALL=C sort -u
cat _work/rootfs/etc/default/romver.conf
printf '\n--- ARM64 userland / library dependencies ---\n'
for v in _work/rootfs/{sbin/{init,procd},usr/sbin/{lighttpd,sxcgi,sxromconf,sxfirmparse},bin/busybox}; do
  echo "$v"; readelf -d "$v" | grep NEEDED || :
done
printf '\n--- sha256 of update, UBI volumes and selected original files ---\n'
sha256sum _work/ap*/*.bin _work/part*.bin _work/ubi/*/* _work/rootfs/{init,sbin/{init,procd},bin/busybox,usr/sbin/{lighttpd,sxcgi,sxromconf},etc/lighttpd/AP-703W6_Em/lighttpd.conf,lib/sxfunctions/sxinit.sh}
