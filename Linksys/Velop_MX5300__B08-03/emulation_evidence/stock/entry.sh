#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
export LC_ALL=C
mount -t proc proc /proc
mount -t sysfs sysfs /sys
echo '[lab] Loading virtio drivers for ARM virt'
for m in virtio_mmio virtio-rng failover net_failover virtio_net virtio_console; do
    insmod /lab/$m.ko || echo "[lab] insmod failure: $m"
done
sleep 1
diag=/dev/console
for path in /sys/class/virtio-ports/*/dev; do
    [ -e "$path" ] || continue
    dev=$(cat "$path")
    mknod /lab/diag c "${dev%:*}" "${dev#*:}" && diag=/lab/diag
    break
done
echo "[lab] diagnostic output $diag"
ip link set eth0 up
ip addr add 192.168.1.1/24 dev eth0
ip addr show
umount /sys
umount /proc
echo '[lab] exec firmware /sbin/init'
/bin/sh /lab/observe.sh >"$diag" 2>&1 &
exec /sbin/init
