#!/usr/bin/env bash
# Build the initramfs for the B08-13 PoC VM (host side).
#   build_boot.sh <rootfs_with_mnt_app> <work_dir> <kmod_dir> <lab_dir>
# <rootfs_with_mnt_app>: vendor rootfs with the SquashFS app partition extracted at /mnt/app
# <kmod_dir>:  extracted Debian linux-image-6.1.0-50-armmp /lib/modules/... tree (nandsim, fat, vfat, nls)
# <lab_dir>:   $work_dir/emu/lab (overlay root: /lab/... in the guest)
set -eu
export PATH="$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH"   # cpio lives in the conda env
R=$1; W=$2; KM=$3; LAB=$4
KV=6.1.0-50-armmp
E=$W/emu; mkdir -p "$E" "$LAB/poc"
KD=$KM/lib/modules/$KV/kernel
for m in $HOME/datasets/kernels/arm_virt/modules/{virtio_mmio,virtio_blk,failover,net_failover,virtio_net}.ko \
         $KD/drivers/mtd/nand/raw/nandsim.ko $KD/drivers/mtd/{mtd_blkdevs,mtdblock}.ko $KD/drivers/watchdog/softdog.ko; do
 cp "$m" "$LAB/"
done
HERE=$(cd "$(dirname "$0")" && pwd)
cp "$HERE/guest_start.sh" "$LAB/start"; cp "$HERE/guest_prepare.sh" "$LAB/prepare"
cp "$HERE/usb_mount_shim.sh" "$LAB/usbmount_shim"
chmod 755 "$LAB/start" "$LAB/prepare" "$LAB/usbmount_shim"
# rootfs.cpio only has to be rebuilt when the extraction changes: pass "rootfs" to force it
if [ "${5:-}" = rootfs ] || [ ! -f "$E/rootfs.cpio" ]; then
( cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio -0 -o -H newc --owner=0:0 > "$E/rootfs.cpio" )
fi
# /proc/mtd with the NVS4 partition table from the firmware device tree
python3 -I "$HERE/../fdt_mtd_table.py" "$W/extract/fdt.img" --mtd > "$W/emu/mtd-raw.txt"
python3 -I "$HERE/make_fake_mtd.py" "$W/emu/mtd-raw.txt" "$LAB/fake_mtd"
rm -f "$R/proc/mtd"
( cd "$E" && find lab -print0 | LC_ALL=C sort -z | cpio -0 -o -H newc --owner=0:0 > "$E/overlay.cpio" )
cat "$E/rootfs.cpio" "$E/overlay.cpio" > "$E/boot.cpio"
ls -la "$E"/*.cpio "$LAB/poc"
