#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '[B04] bootstrap virtio modules'
for m in virtio_mmio failover net_failover virtio_net; do
    /sbin/insmod /lab/$m.ko
    echo "[B04] insmod $m rc=$?"
done
ls -l /init /sbin/init /bin/busybox /bin/sh /dev
[ -c /dev/null ] || mknod /dev/null c 1 3
/bin/sh /lab/observe </dev/console >/dev/console 2>&1 &
echo '[B04] exec firmware BusyBox init'
exec /bin/busybox init
