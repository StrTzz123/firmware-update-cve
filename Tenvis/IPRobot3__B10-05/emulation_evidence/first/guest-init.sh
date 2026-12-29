#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin HOME=/root
/bin/busybox --install -s
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t proc proc /proc
mount -t sysfs sysfs /sys
exec </dev/console >/dev/console 2>&1
ulimit -c 0
echo '[B10] init started'
uname -a
for mod in virtio_mmio virtio-rng failover net_failover virtio_net; do insmod /lab/$mod.ko; done
ifconfig lo 127.0.0.1 up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
D=/mnt/mtd/ipc
snapshot() {
    echo "[B10] snapshot $1"
    cat /proc/uptime
    ip addr
    route -n
    ps -o pid,ppid,stat,comm,args
    echo "[B10] netstat begin $1"
    netstat -lntup
    echo "[B10] netstat end $1"
    cat /proc/net/tcp /proc/net/udp
}
echo '[B10] launching original /mnt/mtd/ipc/run'
( "$D/run"; echo "[B10] run exited rc=$?" ) &
sleep 7
snapshot early
sleep 24
snapshot late
sleep 13
snapshot final
echo '[B10] poweroff'
sync
poweroff -f
sleep 10
