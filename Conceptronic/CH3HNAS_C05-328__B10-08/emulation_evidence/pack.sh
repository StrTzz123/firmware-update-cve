#!/bin/bash
set -euo pipefail
source "$HOME/lab_runs/B10-08/out/env.sh"
case "$1" in stock|adapted) mode=$1;; *) exit 2;; esac
g="$W/guest-$mode"
mkdir "$g"
cp -a "$W/rootfs/." "$g/"
mkdir "$g/lab"
mv "$g/usr" "$g/lab/payload"
cp -a "$W/boot-usr" "$g/usr"
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko "$g/lab/"
CGO_ENABLED=0 GOARCH=arm GOARM=7 GOOS=linux GOWORK=off GOPROXY=off go build -trimpath -ldflags="-s -w" -o "$g/lab/early" "$S/early.go"
if [[ $mode == stock ]]; then
    touch "$g/lab/stock"
else
    s=etc/sysconfig/libexec/modules/service/service_mount_system
    sed -i 's|^/bin/dd if=/dev/mtdblock3 .*|echo "[lab] using extracted SquashFS and volatile config"|;s|^/bin/mount -t squashfs /dev/ram1 /usr$|/lab/early bind /lab/payload /usr|;s|^/bin/mount -t jffs2 /dev/mtdblock4 |/lab/early bind /lab/cfg |' "$g/$s"
    diff -u "$W/rootfs/$s" "$g/$s" >"$O/storage.diff" || test "$?" = 1
fi
(cd "$g" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --reproducible >"$W/$mode.cpio")
