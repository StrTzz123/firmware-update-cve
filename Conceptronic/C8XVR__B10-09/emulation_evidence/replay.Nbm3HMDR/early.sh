#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "=== B10-09 setup before vendor init ==="
mount -t proc proc /proc
mount -t sysfs sysfs /sys
cat /proc/version
cat /proc/cmdline
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do
    /sbin/insmod /lab/$m.ko
    echo "insmod $m rc=$?"
done
/sbin/ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
/sbin/ifconfig -a
umount /sys
umount /proc
/bin/sh /lab/observe &
echo "=== exec /sbin/init (original) ==="
exec /sbin/init
