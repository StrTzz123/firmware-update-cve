#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '[lab] ramdisk pre-init'
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/shm
mount -t tmpfs tmpfs /dev/shm
for k in virtio_mmio failover net_failover virtio_net virtio_console virtio-rng; do
  insmod /lab/$k.ko || echo "[lab] insmod failed $k"
done
sleep 1
ifconfig lo up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
ifconfig eth0
if [ -c /dev/vport0p1 ]; then
  /lab/observe </dev/null >/dev/vport0p1 2>&1 &
else
  echo '[lab] no virtio port'
  /lab/observe </dev/null >/dev/console 2>&1 &
fi
echo '[lab] exec /sbin/init'
exec /sbin/init
