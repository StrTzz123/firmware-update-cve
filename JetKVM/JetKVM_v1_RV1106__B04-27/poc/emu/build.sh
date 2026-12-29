#!/bin/sh
# Build the QEMU-virt lab pieces for JetKVM v1 (B04-27): initramfs + lab disks + tampered package.
#
# usage: build.sh <update_ota.tar> <kerneldir> <modulesdir> <workdir> <pocscriptdir>
#   kerneldir : holds vmlinuz-6.1.0-50-armmp
#   modulesdir: holds virtio_mmio virtio_blk failover net_failover virtio_net crc16 crc32c_generic
#               mbcache jbd2 ext4 .ko files for that kernel (Debian linux-image-6.1.0-50-armmp)
#   workdir   : scratch (report_dir/_work); images/, rootfs/ (debugfs dump) may already exist
set -eu
FW=$1; KDIR=$2; MODS=$3; W=$4; POC=$5
K="$KDIR/vmlinuz-6.1.0-50-armmp"
[ -f "$K" ] || { echo "missing kernel $K" >&2; exit 2; }
mkdir -p "$W"

# 1. vendor images + rootfs dump (read-only on the firmware)
mkdir -p "$W/images"
tar -xf "$FW" -C "$W/images" --no-same-owner uboot.img boot.img system.img
if [ ! -d "$W/rootfs/init" ] && [ ! -f "$W/rootfs/init" ]; then
    mkdir -p "$W/rootfs"
    debugfs -R "rdump / $W/rootfs" "$W/images/system.img" > "$W/debugfs.log" 2>&1 || true
fi

# 2. tampered OTA package (see poc/build_poc_package.sh)
mkdir -p "$W/pocpkg"
sh "$POC/build_poc_package.sh" "$FW" "$W/update_ota_poc.tar" "$W/pocpkg" > "$W/pocpkg/build.log" 2>&1
sed -n '1,40p' "$W/pocpkg/build.log"

# 3. bootstrap initramfs: vendor busybox userland + kernel modules + preinit + the PoC package
mkdir -p "$W/bootstrap/qemu-modules" "$W/bootstrap/dev" "$W/bootstrap/proc" "$W/bootstrap/sys" "$W/bootstrap/newroot"
cp -a "$W/rootfs/init" "$W/rootfs/bin" "$W/rootfs/sbin" "$W/rootfs/lib" "$W/bootstrap/"
for m in virtio_mmio virtio_blk failover net_failover virtio_net crc16 crc32c_generic mbcache jbd2 ext4; do
    cp "$MODS/$m.ko" "$W/bootstrap/qemu-modules/"
done
install -m 0755 "$POC/emu/preinit" "$W/bootstrap/qemu-preinit"
mkdir -p "$W/bootstrap/poc"
cp "$W/update_ota_poc.tar" "$W/bootstrap/poc/update_ota_poc.tar"
( cd "$W/bootstrap" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 2>/dev/null | gzip -1 ) > "$W/disk.cpio.gz"

# 4. lab disks (only copies / scratch files are ever written)
cp "$W/images/system.img" "$W/system-copy.img"
truncate -s 200M "$W/system-copy.img"
# room for the PoC package and its unpacked images (lab copy only)
e2fsck -fp "$W/system-copy.img" >/dev/null 2>&1 || true
resize2fs "$W/system-copy.img" >/dev/null 2>&1
truncate -s 64M "$W/userdata.img"
mke2fs -q -t ext4 -L userdata -F "$W/userdata.img"
truncate -s 64M "$W/slot_a.img"
truncate -s 64M "$W/slot_b.img"
# misc partition stand-in. rk_ota keeps its 32-byte A/B metadata at offset 2048 (reader 0x140a8:
# read(buf, 2048, 32)); magic "AB0\0" (string @0x7c88), slot records at +8 (slot A) and +12 (slot B):
# {priority, tries_remaining, successful_boot, reserved}; slot A is the running, higher-priority slot.
printf 'AB0\0\001\0\0\0\017\007\001\0\016\007\001\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0' > "$W/misc_abdata.bin"
truncate -s 1M "$W/misc.img"
dd if="$W/misc_abdata.bin" of="$W/misc.img" bs=1 seek=2048 conv=notrunc status=none

echo "== lab pieces"
ls -l "$K" "$W/disk.cpio.gz" "$W"/*.img
sha256sum "$W/disk.cpio.gz" "$W/update_ota_poc.tar" "$W/slot_a.img" "$W/slot_b.img" "$W/system-copy.img"
