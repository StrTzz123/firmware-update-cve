#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "=== B16-18 ARM virt setup ==="
for name in virtio_mmio failover net_failover virtio_net virtio-rng; do
    insmod /lab/$name.ko && echo "loaded $name"
done
[ -c /dev/null ] || mknod /dev/null c 1 3
ifconfig lo up
ifconfig eth0 192.168.1.179 netmask 255.255.255.0 up
/lab/observe </dev/null >/dev/console 2>&1 &
echo "=== exec /sbin/init ==="
exec /sbin/init
