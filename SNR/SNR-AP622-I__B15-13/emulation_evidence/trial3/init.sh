#!/bin/sh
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
cat /proc/net/dev
# Select the built-in file layout for this VM, where there is no MTD.
# S10cli then creates /etc/factory.bin in RAM using the virtio LAN MAC.
if [ ! -f /proc/mtd ]; then
    echo '[lab] no MTD: using firmware file-backed factory layout'
    sed -i 's/^nws_setup_factory \$board$/nws_setup_factory virtual/' /etc/uci-defaults/00-snr_factory
    grep '^nws_setup_factory ' /etc/uci-defaults/00-snr_factory
fi
umount /sys
umount /proc
/lab/observe </dev/null >/dev/ttyAMA1 2>&1 &
echo "[lab] exec /sbin/init"
exec /sbin/init
