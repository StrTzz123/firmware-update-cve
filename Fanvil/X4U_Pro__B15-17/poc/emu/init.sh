#!/bin/sh
# /init of the lab initramfs: devices, virtio modules, then the vendor /sbin/init (inittab -> rcS).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '[B15-17 lab] ARM virt early init'
for m in virtio_mmio virtio-rng failover net_failover virtio_net; do
	insmod "/lab/$m.ko" || echo "[B15-17 lab] module failed: $m"
done
echo '[B15-17 lab] exec vendor /sbin/init'
exec /sbin/init
