#!/usr/bin/env bash
# Build the initramfs for the B13-20 emulation run from the extracted 6.17.02 rootfs.
# usage: prep_guest.sh <report_dir> <rootfs_dir> <this script's directory>
# The vendor rootfs is copied as is. The only edits are in the COPY's /etc/inittab (QEMU virt has
# ttyAMA0 instead of ttyAM0 and devtmpfs instead of mdev) plus added files under /lab (kernel
# modules, NAND-flash tool stubs, PoC helper scripts).
set -euo pipefail
RD=$1; FW=$2; HERE=$3
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W=$RD/_work; G=$W/guest; K=$HOME/datasets/kernels/arm_virt
[ -d "$FW/etc" ] || { echo "rootfs not found: $FW" >&2; exit 1; }
rm -rf "$G"; mkdir -p "$G/lab/poc" "$G/lab/stub" "$W/tmp"
cp -a "$FW"/. "$G"/
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$G/lab/"
ln -s sbin/init "$G/init"
cp "$HERE"/guest/lab/setup "$G/lab/setup"
cp "$HERE"/guest/lab/poc/*.sh "$G/lab/poc/"
cp "$HERE"/guest/lab/stub/* "$G/lab/stub/"
# same stubs also in /sbin: aistreamer and the vendor boot scripts use PATH=/bin/:/sbin/:/usr/bin/:/usr/sbin...
# (etc/init.d/rcS:3), so children spawned by aistreamer system() resolve the stubs first. No vendor file is changed.
chmod 755 "$G"/lab/setup "$G"/lab/poc/*.sh "$G"/lab/stub/*
for t in nandwrite flash_eraseall fw_setenv fw_printenv; do [ -e "$G/sbin/$t" ] || cp "$G/lab/stub/$t" "$G/sbin/$t"; done
chmod 755 "$G"/sbin/nandwrite "$G"/sbin/flash_eraseall "$G"/sbin/fw_setenv "$G"/sbin/fw_printenv
sed -i -e 's/^ttyAM0:/ttyAMA0:/' -e 's/-t ramfs mdev \/dev/-t devtmpfs devtmpfs \/dev/' \
       -e '/^::sysinit:\/bin\/echo \/sbin\/mdev/d' -e 's@^::sysinit:/sbin/mdev -s@::sysinit:/lab/setup@' "$G/etc/inittab"
diff -u "$FW/etc/inittab" "$G/etc/inittab" > "$W/inittab.diff" || true
(cd "$G" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 2>/dev/null | gzip -1 > "$W/poc.cpio.gz")
echo "guest rootfs prepared: $(find "$G" | wc -l) entries, initramfs $(stat -c %s "$W/poc.cpio.gz") bytes"
