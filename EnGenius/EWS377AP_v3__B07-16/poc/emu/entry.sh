#!/bin/sh
# initramfs entry point (/lab/entry.sh, rdinit=...): bring up the QEMU virt devices the generic
# 6.1 kernel needs, start the lab observers, then hand over to the unmodified vendor /init.
export PATH=/sbin:/usr/sbin:/bin:/usr/bin
exec </dev/console >/dev/console 2>&1
echo '[lab] Setting up QEMU virt devices, then exec /init'
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in virtio_mmio virtio_console failover net_failover virtio_net; do
    insmod /lab/$m.ko
    echo "[lab] insmod $m rc=$?"
done
cat /proc/net/dev
umount /sys
umount /proc
/bin/sh /lab/observe.sh &
/bin/sh /lab/poc.sh &
exec /init
