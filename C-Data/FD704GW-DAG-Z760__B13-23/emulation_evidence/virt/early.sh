#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "=== B13 virtual NIC and monitor ==="
for name in failover net_failover virtio_mmio virtio_net; do
    /sbin/insmod "/lab/$name.ko" || echo "insmod $name failed"
done
/sbin/ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
/lab/observe </dev/null >/dev/console 2>&1 &
echo "=== B13 exec vendor /init, PID $$ ==="
exec /init
