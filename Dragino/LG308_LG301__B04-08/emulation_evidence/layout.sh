#!/usr/bin/env bash
set -eu
source "$HOME/lab_runs/B04-08/out/env.sh"
{
    date -u
    sha256sum sample.fw
    file sample.fw
    cat "$OUT/binwalk.txt"
    unsquashfs -s -offset 1441792 sample.fw
    echo '== extracted executables =='
    (cd "$WORK/rootfs"
    cat etc/openwrt_release
    for exe in bin/busybox sbin/init sbin/procd sbin/ubusd sbin/netifd sbin/rpcd usr/sbin/uhttpd usr/sbin/dropbear usr/sbin/dnsmasq; do
        if test -f "$exe" && ! test -L "$exe"; then
            file "$exe"
            readelf -h "$exe"
        fi
    done)
    echo '== original SquashFS entries, including dev/console =='
    unsquashfs -lln -offset 1441792 sample.fw
    echo '== unpacked tree =='
    (cd "$WORK/rootfs"; find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3)
} > "$OUT/layout.txt" 2>&1
