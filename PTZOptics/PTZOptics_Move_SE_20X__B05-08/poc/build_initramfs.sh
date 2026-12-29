#!/usr/bin/env bash
# B05-08 PoC - build the QEMU initramfs from the vendor partitions extracted by unpack.py.
# usage: build_initramfs.sh <extracted_workdir> <lab_outdir>
# Everything is hard-linked from the extraction (no copy); only /init, /lab/*.ko, /etc/inittab
# and /sbin/reboot (lab shell + reboot hook, see poc/guest/) are added. Vendor binaries,
# scripts and configs are used unmodified.
set -euo pipefail
W=$1; L=$2
export PATH=$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH
K=$HOME/datasets/kernels/arm_virt
HERE=$(cd "$(dirname "$0")" && pwd)
rm -rf "$L/tree"; mkdir -p "$L/tree/userdata"
cp -al "$W/rootfs/." "$L/tree/"
cp -al "$W/miservice/." "$L/tree/config/"
cp -al "$W/customer/." "$L/tree/customer/"
cp -al "$W/data_ext/." "$L/tree/data_ext/"
cp -al "$W/upgrade/userdata/hsi" "$L/tree/userdata/"     # package layout: userdata/hsi/hive/*
mkdir -p "$L/tree/lab"
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$L/tree/lab/"
install -m755 "$HERE/guest/init" "$L/tree/init"
rm -f "$L/tree/etc/inittab" "$L/tree/sbin/reboot"
install -m644 "$HERE/guest/inittab" "$L/tree/etc/inittab"
install -m755 "$HERE/guest/reboot_hook" "$L/tree/sbin/reboot"
# lab diagnostic copy of the vendor lighttpd config: only server.errorlog is set, so that the
# vendor lighttpd auth error messages become readable (stock config logs nowhere)
sed 's#^server.errorlog.*#server.errorlog = "/dev/light.err"#' "$L/tree/customer/lighttpd/config/lighttpd.conf" \
    | grep -v '^debug.log-state-handling' > "$L/tree/customer/lighttpd/config/lighttpd.diag.conf"
( cd "$L/tree" && find . -print0 | LC_ALL=C sort -z | cpio --null --create --format=newc --owner=0:0 > "$L/system.cpio" ) 2>/dev/null
ls -l "$L/system.cpio"
sha256sum "$L/system.cpio" "$K/vmlinuz-6.1.0-50-armmp"
