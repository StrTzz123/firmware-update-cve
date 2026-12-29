#!/usr/bin/env bash
# Host-side build of the full-system VM inputs (Debian arm64 kernel + vendor rootfs as initramfs).
#   build.sh <_work> <scripts_dir> <firmware.bin>
set -euo pipefail
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
W="$1"; S="$2"; FW="$3"
cd "$W"
# 1. kernel modules for the QEMU virt NIC/bridge, taken from the Debian netboot initrd
mkdir -p extra modx
( cd modx && gzip -dc "$W/debian/initrd.gz" | cpio -idm --quiet --no-absolute-filenames \
    'lib/modules/*/virtio_mmio.ko' 'lib/modules/*/failover.ko' 'lib/modules/*/net_failover.ko' \
    'lib/modules/*/virtio_net.ko' 'lib/modules/*/bridge.ko' 'lib/modules/*/8021q.ko' \
    'lib/modules/*/stp.ko' 'lib/modules/*/llc.ko' 'lib/modules/*/mrp.ko' 'lib/modules/*/garp.ko' )
find modx -type f -name '*.ko' -exec cp -t extra {} +
# 2. device tree: QEMU virt DTB with only the model string changed
qemu-system-aarch64 -name B15-13 -accel tcg -cpu cortex-a53 -smp 2 -m 1024M -nodefaults -no-user-config \
    -display none -monitor none -no-reboot -machine virt,gic-version=2,dumpdtb=virt.dtb \
    -serial null -serial null -netdev user,id=n0,restrict=on -device virtio-net-device,netdev=n0,mac=52:54:00:15:13:01
python "$S/board.py" "$W"
# 3. vendor rootfs -> newc archive, then append lab files and the PoC images
( cd rootfs && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet ) > root.cpio
cp "$FW" orig.fw
python "$S/pack.py" "$W" "$S"
ls -la boot.cpio board.dtb extra
