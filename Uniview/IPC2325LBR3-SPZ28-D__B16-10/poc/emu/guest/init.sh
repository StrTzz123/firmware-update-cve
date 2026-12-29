#!/bin/sh
# rdinit for the QEMU boot: mount the kernel filesystems, then hand over to the
# firmware's own /sbin/init (BusyBox init -> /etc/inittab -> rcS -> init.sh).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/program/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in virtio_mmio failover net_failover virtio_net; do
    if [ -e /lab/$m.ko ]; then insmod /lab/$m.ko 2>/dev/null; fi
done
echo '[lab] exec firmware /sbin/init'
exec /sbin/init
