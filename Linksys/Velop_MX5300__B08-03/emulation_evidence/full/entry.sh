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
for nic in /sys/class/net/eth*; do
    if [ "$(cat "$nic/address")" = "52:54:00:08:03:01" ]; then
        lan=${nic##*/}
        ip link set "$lan" name br0
        if [ "$lan" != eth5 ] && [ -e /sys/class/net/eth5 ]; then
            ip link set eth5 name "$lan"
        fi
        break
    fi
done
ip link set br0 up
echo '[lab] br0 is a renamed virtio NIC; the firmware assigns the LAN address'
ip addr show
umount /sys
umount /proc
echo '[lab] exec firmware /sbin/init'
/bin/sh /lab/observe.sh </dev/null >"$diag" 2>&1 &
exec /sbin/init
