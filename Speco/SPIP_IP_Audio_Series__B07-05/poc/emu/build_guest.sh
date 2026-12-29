#!/usr/bin/env bash
# Build the lab initramfs for the full-system QEMU boot of the vendor app partition.
# usage: build_guest.sh <lab_dir> <debs_dir> <kernel_modules_dir> <out.cpio.gz> [files to put in /lab ...]
#   lab_dir:  rootfs/ (JFFS2 content), sysroot/lib/ (glibc armel + compat libc.so.0), labflash.so
#   debs_dir: the Debian armel .deb files kept in ../emulation_evidence/support (busybox, strace)
set -euo pipefail
LAB=$(readlink -f "$1"); DEBS=$(readlink -f "$2"); KMOD=$(readlink -f "$3"); OUT=$(readlink -f "$4"); shift 4
stage=$(mktemp -d "$LAB/stage.XXXXXX")
pkg=$(mktemp -d "$LAB/pkg.XXXXXX")
trap 'rm -rf "$stage" "$pkg"' EXIT
mkdir -p "$stage"/{bin,dev,proc,sys,tmp,etc,lib,lab,usr/bin,usr/sbin,sbin,var,root,mnt,data,fwup,home}
for d in "$DEBS"/*.deb; do dpkg-deb -x "$d" "$pkg"; done
cp -a "$LAB/rootfs" "$stage/app"
cp "$pkg/bin/busybox" "$stage/bin/busybox"; ln -s busybox "$stage/bin/sh"
cp "$pkg/usr/bin/strace" "$stage/lab/strace" || true
cp "$KMOD"/{virtio_mmio,failover,net_failover,virtio_net}.ko "$stage/lab/"
cp -a "$LAB/sysroot/lib/." "$stage/lib/"
cp "$LAB/labflash.so" "$stage/lab/"
for f in "$@"; do cp "$f" "$stage/lab/"; done
cp "$(dirname "$0")/init" "$stage/init"; chmod +x "$stage/init"
# glibc name-service pieces (uClibc has them built in) and a minimal /etc for them
printf 'hosts: files dns\n' > "$stage/etc/nsswitch.conf"
printf '127.0.0.1\tlocalhost\n192.168.0.1\tspk\n' > "$stage/etc/hosts"
printf 'nameserver 192.168.0.2\n' > "$stage/etc/resolv.conf"
(cd "$stage" && find . -print0 | LC_ALL=C sort -z | cpio --null --quiet -o --owner=0:0 -H newc | gzip -1n) > "$OUT"
echo "initramfs: $OUT ($(stat -c %s "$OUT") bytes)"
