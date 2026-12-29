#!/bin/sh
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
echo "LAB_START: virtio on ARM virt, then exec firmware /sbin/init"
for m in virtio_mmio failover net_failover virtio_net; do
    insmod /lab/$m.ko
    echo "LAB insmod $m rc=$?"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.1.10 netmask 255.255.255.0 up
/lab/observe </dev/null >/dev/console 2>&1 &
exec /sbin/init
