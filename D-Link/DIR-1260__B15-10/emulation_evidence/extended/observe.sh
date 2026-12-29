#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
    echo "[B15] snapshot $1"
    cat /proc/uptime
    ps
    ifconfig -a
    echo "[B15] netstat $1"
    LD_LIBRARY_PATH=/lab /lab/busybox netstat -lntup || LD_LIBRARY_PATH=/lab /lab/busybox netstat -lntu
    echo "[B15] done $1"
    for f in tcp tcp6 udp udp6; do echo "/proc/net/$f"; cat "/proc/net/$f"; done
    ls -l /var/run
}
sleep 9
cat /proc/version /proc/cmdline /proc/mounts
snapshot 1
sleep 23
snapshot 2
sleep 31
snapshot 3
cat /proc/net/unix
echo '[B15] syslog'
/usr/bin/logread | tail -100
echo '[B15] end'
