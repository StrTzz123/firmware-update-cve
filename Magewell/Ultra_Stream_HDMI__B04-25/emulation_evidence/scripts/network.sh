#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
exec >/dev/console 2>&1
echo '=== B04 network start ==='
for mod in virtio_mmio failover net_failover virtio_net virtio-rng; do
    insmod "/lab/$mod.ko"
    echo "insmod $mod exit=$?"
done
ifconfig lo up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
ifconfig -a
echo '=== B04 network end ==='
(
    sleep 25
    if [ ! -f /run/b04-rc-complete ]; then
        echo '=== B04 still in rc at 25s ==='
        ps w
        netstat -lntup
    fi
) </dev/null >/dev/console 2>&1 &
exit 0
