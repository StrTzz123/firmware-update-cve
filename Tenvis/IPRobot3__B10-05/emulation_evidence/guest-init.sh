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
    netstat -lntu
    echo "[B10] netstat end $1"
    cat /proc/net/tcp /proc/net/udp /proc/net/tcp6 /proc/net/udp6
    for p in $(pidof ipc_server mdns onvif sd_detect httpd); do
        echo "[B10] pid=$p comm=$(cat /proc/$p/comm)"
        ls -l /proc/$p/fd 2>/dev/null | grep 'socket:\['
    done
}
case "$b10mode" in
    media)
        echo '[B10] diagnostic: empty PTZ, light and DVR device files in devtmpfs'
        for device in motor light dvr_common dvr_enc dvr_disp fosd11 isp0; do
            test -e "/dev/$device" || touch "/dev/$device"
        done
        ;; 
    motor|focus)
        echo '[B10] diagnostic only: /dev/motor linked to /dev/null'
        ln -s /dev/null /dev/motor
        ;;
    static)
        echo '[B10] separate static content check with BusyBox httpd, no vendor applications'
        busybox httpd -f -p 8081 -h "$D/web" &
        sleep 2
        snapshot late
        sleep 12
        echo '[B10] poweroff'
        poweroff -f
        sleep 30
        exit
        ;;
esac
echo '[B10] launching original /mnt/mtd/ipc/run'
if [ "$b10mode" = focus ]; then
    /lab/strace -f -y -e trace=open,openat -o /tmp/opens.log "$D/run" &
elif [ "$b10mode" = media ]; then
    /lab/strace -f -y -e trace=open,openat,ioctl,mmap2 -o /tmp/hw.log "$D/run" &
else
    ( "$D/run"; echo "[B10] run exited rc=$?" ) &
fi
sleep 7
snapshot early
sleep 24
snapshot late
sleep 13
snapshot final
if [ -s /tmp/opens.log ]; then
    echo '[B10] hardware trace begin'
    grep -E 'open(at)?\(' /tmp/opens.log | grep -E '"/(dev|proc|sys)/|ENOENT|ENODEV' | grep -vE '/dev/(null|console|tty")|/lib/(tls|v[567]|neon)|/etc/ld.so|/proc/[0-9]|\.ini"|locale' | tail -110
    echo '[B10] hardware trace end'
fi
if [ -s /tmp/hw.log ]; then
    echo '[B10] hardware trace begin'
    grep -E '/dev/(motor|dvr|light|isp|fosd|fram|video|dsp|reset|i2c|mem|relay|infra|audio|fb)|/proc/(videograph|frammap|driver|isp|dvr)' /tmp/hw.log | head -160
    echo '[B10] hardware trace end'
fi
echo '[B10] dmesg begin'
dmesg
echo '[B10] dmesg end'
echo '[B10] poweroff'
sync
poweroff -f
sleep 10
