#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '[lab] loading virtio for ARM virt'
for mod in virtio_mmio failover net_failover virtio_net virtio-rng; do
    /sbin/insmod /lab/$mod.ko
    echo "[lab] insmod $mod rc=$?"
done
echo '[lab] exec vendor BusyBox init'
exec /sbin/init
