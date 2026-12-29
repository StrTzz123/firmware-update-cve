#!/bin/bash
# Build the lab guest for the B09-22 (Beward DS07P-LP 3.1.0.0.4.27) full-system emulation:
#   initramfs = unmodified vendor files + Debian armel runtime + lab init (guest-init.sh) + virtio modules.
# Derived from the build.sh of the Codex run (../../emulation_evidence/build.sh).
# Usage: build_initramfs.sh <rootfs dir from unpack_udx.py> <deb dir from fetch_runtime.sh> <out guest.cpio>
# Needs cpio (conda env iotverify) and ~/datasets/kernels/arm_virt/modules/*.ko.
set -euo pipefail
rootfs=$1
deb=$2
out=$3
k="$HOME/datasets/kernels/arm_virt"
g=$(mktemp -d "${TMPDIR:-/tmp}/b09-22-guest-XXXXXXXX")
trap 'rm -rf -- "$g"' EXIT
mkdir -p "$g"/{proc,sys,dev,lab,bin,root,etc,run,tmp,var,mnt,usr/bin,usr/lib,config}
cp -a "$rootfs"/. "$g"/
cp "$deb/bin/busybox" "$g/bin/"
ln -sf busybox "$g/bin/sh"
cp -a "$deb/lib/arm-linux-gnueabi/". "$g/lib/"
cp -a "$deb/usr/lib/arm-linux-gnueabi"/libstdc++.so.6* "$deb/usr/lib/arm-linux-gnueabi"/libssl.so.1.0.0 \
      "$deb/usr/lib/arm-linux-gnueabi"/libcrypto.so.1.0.0 "$g/lib/"
for m in virtio_mmio virtio_console virtio-rng failover net_failover virtio_net; do
  cp "$k/modules/$m.ko" "$g/lab/"
done
install -m 755 "$(dirname "$0")/guest-init.sh" "$g/lab/init"
echo 'root:x:0:0:root:/root:/bin/sh' >"$g/etc/passwd"
echo 'root:x:0:' >"$g/etc/group"
echo '127.0.0.1 localhost lab-arm' >"$g/etc/hosts"
chmod 1777 "$g/tmp"
( cd "$g" && find . -print0 | LC_ALL=C sort -z | cpio -o --null -H newc --owner=0:0 ) >"$out"
test -s "$out"
echo "initramfs: $out ($(stat -c %s "$out") bytes)"
sha256sum "$g/usr/ix3000" "$rootfs/usr/ix3000"
cmp "$g/usr/ix3000" "$rootfs/usr/ix3000" && echo "usr/ix3000 in the guest is the unmodified vendor file"
