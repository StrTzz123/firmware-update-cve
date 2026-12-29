#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '[LAB] QEMU virt: prepare virtio-net; exec firmware init'
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in virtio_mmio failover net_failover virtio_net; do
  insmod /lab/$m.ko
  echo "[LAB] insmod $m rc=$?"
done
ifconfig eth0 192.168.1.1 netmask 255.255.255.0 up
umount /sys
umount /proc
/lab/observer </dev/null >/dev/console 2>&1 &
exec /sbin/init
