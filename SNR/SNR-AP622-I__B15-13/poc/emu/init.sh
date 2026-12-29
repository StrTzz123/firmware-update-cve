#!/bin/sh
# Guest /init (initramfs = vendor rootfs). Same recipe as emulation_evidence/ (Codex):
# load virtio networking from the Debian netboot initrd, then exec the vendor /sbin/init.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo "[lab] preparing virt networking before firmware init"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
module_dir="/lib/modules/$(uname -r)"
mkdir -p "$module_dir"
mv /lab/*.ko "$module_dir/"
for mod in virtio_mmio failover net_failover virtio_net llc stp bridge mrp garp 8021q; do
    insmod "$module_dir/$mod.ko" || echo "[lab] insmod failed $mod"
done
# QEMU virt has no MTD: use the firmware's own file-backed factory layout (seeded in the cpio).
sed -i 's/^nws_setup_factory \$board$/nws_setup_factory virtual/' /etc/uci-defaults/00-snr_factory
# Seed the 4 KiB file-backed factory with only the test NIC MAC at the LAN offset (0x10).
if [ ! -f /etc/factory.bin ] && [ "$(cat /sys/class/net/eth0/address)" = 52:54:00:15:13:01 ]; then
    dd if=/dev/zero of=/etc/factory.bin bs=4096 count=1
    printf '\122\124\000\025\023\001' | dd of=/etc/factory.bin bs=1 seek=16 conv=notrunc
    echo '[lab] factory file seeded with virtio LAN MAC only'
fi
umount /sys
umount /proc
/lab/poc </dev/null >/dev/ttyAMA1 2>&1 &
echo "[lab] exec /sbin/init"
exec /sbin/init
