#!/usr/bin/env bash
set -euo pipefail
source "$HOME/lab_runs/B04-08/out/env.sh"
{
    for path in bin/busybox sbin/init sbin/procd sbin/netifd usr/sbin/uhttpd etc/config/network etc/config/uhttpd etc/config/http.conf www/index.html www/home.html; do
        unsquashfs -processors 1 -cat -offset 1441792 sample.fw "$path" | cmp "$WORK/rootfs/$path" -
        echo "matches original SquashFS: $path"
    done
    cd "$WORK/rootfs"
    grep -E 'listen_http|option .*config.*http.conf|option home |cgi_prefix|ubus_prefix' etc/config/uhttpd
    grep -nE 'PX5G_BIN=|OPENSSL_BIN=|-s .*UHTTPD_CERT|-f .*UHTTPD_CERT' etc/init.d/uhttpd
    for path in etc/uhttpd.crt etc/uhttpd.key usr/sbin/px5g usr/bin/openssl; do
        if test -e "$path" || test -L "$path"; then echo "present: $path"; else echo "absent: $path"; fi
    done
    cat etc/rc.d/S15vt_setdate
    ls -ld var
} > "$OUT/file-checks.txt" 2>&1
