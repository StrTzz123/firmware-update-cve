#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
bb=/bin/busybox
$bb mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '[lab] bootstrap for ARM virt'
$bb mount -t proc proc /proc
$bb mount -t sysfs sysfs /sys
$bb mkdir -p /dev/pts /dev/shm
$bb mount -t devpts devpts /dev/pts
for m in virtio_mmio virtio-rng failover net_failover virtio_net; do
    echo "[lab] insmod $m"
    $bb insmod "/lab/$m.ko"
done
$bb sleep 1
$bb ifconfig lo 127.0.0.1 up
$bb ifconfig eth0 192.168.76.10 netmask 255.255.255.0 up
# No default route. Only the HTTP port is forwarded to loopback on the host.
/bin/sh /lab/observe </dev/null >/dev/console 2>&1 &
echo '[lab] exec /sbin/init'
exec /sbin/init
