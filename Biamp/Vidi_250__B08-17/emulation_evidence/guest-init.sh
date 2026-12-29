#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo "[lab] setting up virtio before firmware init"
for mod in virtio_mmio failover net_failover virtio_net virtio-rng virtio_console; do
    insmod "/lab/$mod.ko" || echo "[lab] insmod $mod failed"
done
sleep 1
ifconfig lo up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
ifconfig eth0
if test -c /dev/vport0p1; then
    /lab/observe > /dev/vport0p1 2>&1 </dev/null &
else
    echo "[lab] diagnostic output on ttyAMA0"
    /lab/observe </dev/null &
fi
echo "[lab] exec /sbin/init (firmware)"
exec /sbin/init
