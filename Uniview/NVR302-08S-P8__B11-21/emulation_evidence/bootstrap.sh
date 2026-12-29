#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/program/bin
export LD_LIBRARY_PATH=/lib:/program/lib
echo "B11 bootstrap mode=$(cat /b11/mode)"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in virtio_mmio failover net_failover virtio_net; do
    insmod "/b11/$m.ko"
    echo "B11 insmod $m rc=$?"
done
umount /sys
umount /proc
/bin/sh /b11/observe.sh </dev/null >/dev/console 2>&1 &
echo 'B11 exec firmware /sbin/init'
exec /sbin/init
