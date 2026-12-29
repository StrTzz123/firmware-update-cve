#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/program/bin
echo '[lab] once observer'
snapshot() {
    echo "[lab] SNAP $1"
    cat /proc/uptime
    uname -a
    ifconfig -a
    route -n
    ps
    echo "[lab] NETSTAT $1"
    netstat -lntup || netstat -lntu || netstat -an
    echo "[lab] SOCKETS $1"
    for f in /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6; do
        echo "$f"
        cat "$f"
    done
    echo "[lab] ENDNET $1"
    for proc in /proc/[0-9]*/fd; do
        sockets=$(ls -l "$proc" 2>/dev/null | grep 'socket:')
        if [ -n "$sockets" ]; then echo "$proc"; echo "$sockets"; fi
    done
    echo "[lab] ENDSNAP $1"
}
sleep 4
echo '[lab] mounts, flash devices and addresses'
cat /proc/mounts
cat /proc/mtd
ls -ld /dev/mtd* /config /calibration /tmp/bin /tmp/manuinfo* /proc/driver/* /sys/firmware/devicetree/base/chosen/*
snapshot early
if [ -f /lab/extra ]; then
    /bin/sh /lab/extra &
fi
sleep 7
snapshot middle
sleep 13
snapshot late
echo '[lab] FINISHED'
