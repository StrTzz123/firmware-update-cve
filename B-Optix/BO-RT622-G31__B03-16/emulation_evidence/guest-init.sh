#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "[lab] loading drivers for virt"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
for m in virtio_mmio virtio_console virtio-rng failover net_failover virtio_net llc stp bridge; do
    insmod "/lib/modules/$(uname -r)/$m.ko"
    echo "[lab] insmod $m status=$?"
done
ls /sys/class/net/
ls /dev/hvc*
cat /proc/version
# Firmware init sets up its own proc/sysfs/devtmpfs. Retain an open console fd.
umount /dev
umount /sys
umount /proc
/lab/observe &
echo "[lab] exec firmware /sbin/init"
exec /sbin/init
