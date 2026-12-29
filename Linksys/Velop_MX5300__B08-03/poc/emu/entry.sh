#!/bin/sh
# rdinit for the B08-03 lab guest (Linksys Velop MX5300 1.1.10.208526, ARMv7/uClibc).
# Boots the UNMODIFIED vendor rootfs (ramfs) and finally exec's the vendor /sbin/init.
# Two virtio-serial ports carry lab output to the host: lab.diag (snapshots), lab.poc (PoC transcript).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
export LC_ALL=C
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
[ -c /dev/null ] || mknod -m 666 /dev/null c 1 3
echo '[lab] loading virtio drivers (Debian armmp kernel 6.1)'
for m in virtio_mmio virtio-rng failover net_failover virtio_net virtio_console; do
    insmod /lab/$m.ko || echo "[lab] insmod failure: $m"
done
diag=/dev/console
poc=/dev/console
tries=0
while [ "$tries" -lt 10 ]; do
    set -- /dev/vport*
    if [ -c "$1" ] && [ -c "$2" ]; then diag="$1"; poc="$2"; break; fi
    sleep 1
    tries=$((tries+1))
done
[ -c /dev/virtio-ports/lab.diag ] && diag=/dev/virtio-ports/lab.diag
[ -c /dev/virtio-ports/lab.poc ] && poc=/dev/virtio-ports/lab.poc
echo "[lab] diag=$diag poc=$poc"
# The firmware configures its LAN bridge as "br0": give the host-facing NIC that name.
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
umount /sys
umount /proc
echo '[lab] exec vendor /sbin/init'
LAB_DIAG_OUT="$diag" /bin/sh /lab/observe.sh </dev/null >"$diag" 2>&1 &
LAB_POC_OUT="$poc" /bin/sh /lab/poc.sh </dev/null >"$poc" 2>&1 &
exec /sbin/init
