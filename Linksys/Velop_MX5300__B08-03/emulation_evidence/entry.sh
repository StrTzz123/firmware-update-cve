#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
export LC_ALL=C
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
[ -c /dev/null ] || mknod -m 666 /dev/null c 1 3
echo '[lab] Loading virtio drivers for ARM virt'
for m in virtio_mmio virtio-rng failover net_failover virtio_net virtio_console; do
    insmod /lab/$m.ko || echo "[lab] insmod failure: $m"
done
diag=/dev/console
tries=0
while [ "$tries" -lt 6 ]; do
    sleep 1
    for f in /dev/vport*; do
        [ -c "$f" ] || continue
        diag="$f"
        break 2
    done
    tries=$((tries+1))
done
cat /proc/modules
ls -l /dev/vport* /sys/class/virtio-ports/
echo "[lab] diagnostic output $diag"
ip link set eth0 up
ip addr add 192.168.1.1/24 dev eth0
ip addr show
umount /sys
umount /proc
echo '[lab] exec firmware /sbin/init'
/bin/sh /lab/observe.sh </dev/null >"$diag" 2>&1 &
exec /sbin/init
