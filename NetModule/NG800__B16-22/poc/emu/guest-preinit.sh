#!/bin/sh
# All mounts and writes below are in the disposable QEMU guest.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp
mount -t tmpfs tmpfs /run
mount -t tmpfs tmpfs /var
mount -t tmpfs tmpfs /overlay
echo "[lab] firmware entry"
cat /etc/release-info
for n in virtio_mmio failover net_failover virtio_net virtio_console virtio-rng; do
    insmod /lab/$n.ko || echo "[lab] insmod $n failed"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
ip -o addr show
# Use the original post-mount section, leaving device-specific flash/pivot out.
sed -n '/^# create essential directories/,$p' /etc/preinit > /lab/after-mounts
test -s /lab/after-mounts || exit 1
echo '[lab] running firmware /etc/preinit from # create essential directories'
/lab/observe </dev/null >/dev/console 2>&1 &
exec /bin/sh /lab/after-mounts
