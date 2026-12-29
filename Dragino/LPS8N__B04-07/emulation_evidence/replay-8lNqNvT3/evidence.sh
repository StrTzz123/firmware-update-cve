#!/usr/bin/env bash
set -euo pipefail
{
 date -Is
 hostname; uname -sm
 qemu-system-mips --version
 python --version
 curl --version | head -1
 unsquashfs -version || :
 sha256sum emu_boot_probe.py "$HOME"/datasets/kernels/mipseb/vmlinux-* "$HOME"/datasets/kernels/mipseb/modules/*.ko
 cat _work/rootfs/etc/banner
 cat _work/rootfs/etc/openwrt_release
 cat _work/rootfs/etc/inittab
 grep -E '^(config|[[:space:]]+option (ifname|proto|type|ipaddr|netmask)[[:space:]])' _work/rootfs/etc/config/network
 grep -E 'listen_|option .config.|option (home|cgi_prefix|cert|key) ' _work/rootfs/etc/config/uhttpd
 for f in etc/uhttpd.crt etc/uhttpd.key usr/bin/openssl usr/sbin/px5g; do
   if [[ -e "_work/rootfs/$f" ]]; then echo "/$f present"; else echo "/$f absent"; fi
 done
 ls -ld _work/rootfs/var _work/rootfs/lib/modules/*
 ls -l _work/rootfs/etc/rc.d/S*
} >out/environment.txt
