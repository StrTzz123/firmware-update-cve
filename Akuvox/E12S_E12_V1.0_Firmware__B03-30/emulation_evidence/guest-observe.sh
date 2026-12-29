#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/app/bin
export LD_LIBRARY_PATH=/app/lib:/lib:/usr/lib
n=0
while [ ! -d /tmp/ipc ] && [ "$n" -lt 15 ]; do sleep 1; n=$((n+1)); done
snapshot() {
    echo "=== $1 ==="
    cat /proc/uptime
    uname -a
    cat /proc/cmdline
    cat /proc/mounts
    ls -l /proc/1/exe
    ifconfig -a
    route -n
    ps
    echo "=== $1 NET BEGIN ==="
    netstat -lntup
    echo "=== $1 NET END ==="
    netstat -lnxp
    echo "=== $1 END ==="
}
sleep 8
snapshot STOCK
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
ifconfig lo up
sleep 4
snapshot LAN
echo '=== READY ==='
sleep 12
snapshot FINAL
echo '=== DMESG BEGIN ==='
dmesg
echo '=== DMESG END ==='
echo '=== DONE ==='
