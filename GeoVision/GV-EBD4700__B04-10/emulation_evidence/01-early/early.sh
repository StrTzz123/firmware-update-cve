#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '[B04] bootstrap virtio modules'
for m in virtio_mmio failover net_failover virtio_net; do
    /sbin/insmod /lab/$m.ko
    echo "[B04] insmod $m rc=$?"
done
/bin/sh /lab/observe </dev/console >/dev/console 2>&1 &
echo '[B04] exec firmware /init'
exec /init
