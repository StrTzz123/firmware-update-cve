#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '=== B15 ARM virt early init ==='
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do
  insmod /lab/$m.ko
done
uname -a
ifconfig -a
umount /sys
umount /proc
echo '=== exec vendor /sbin/init ==='
exec /sbin/init
