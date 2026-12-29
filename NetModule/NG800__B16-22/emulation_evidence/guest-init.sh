#!/bin/sh
# Temporary QEMU initramfs bootstrap; then hand PID 1 to the original BusyBox init.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts /dev/shm /run /var/run /var/log /var/lock /var/tmp /tmp/progress /tmp/status /nvstatus
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
chmod 1777 /tmp /var/tmp
echo "[lab] firmware entry"
cat /etc/release-info
for n in virtio_mmio failover net_failover virtio_net virtio_console virtio-rng; do
    insmod /lab/$n.ko || echo "[lab] insmod $n failed"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
ip -o addr show
echo '[lab] launching observer and exec /sbin/init'
/lab/observe </dev/null >/dev/console 2>&1 &
exec /sbin/init
