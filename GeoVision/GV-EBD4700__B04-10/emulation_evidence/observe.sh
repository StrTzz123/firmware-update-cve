#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
    echo
    echo "=== B04 SNAP $1 ==="
    cat /proc/uptime
    uname -a
    ps
    ifconfig -a
    route -n
    echo "=== B04 NET $1 ==="
    netstat -lntup || netstat -lntu
    for t in tcp tcp6 udp udp6; do
        echo "/proc/net/$t"
        cat "/proc/net/$t"
    done
    echo "=== B04 END $1 ==="
}
sleep 7
snapshot early
sleep 9
snapshot mid
sleep 15
snapshot final
echo '=== B04 READY ==='
