#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mode=$(cat /lab/mode)
snap() {
    echo "=== SNAP $1 ==="
    cat /proc/uptime
    ps
    ip addr show
    ip route
    echo "=== NETSTAT $1 ==="
    netstat -lntup
    echo "=== ENDNET $1 ==="
    cat /proc/mounts
    for log in /tmp/lighttpd_error.log /tmp/Messages /var/log/messages; do
        if [ -f "$log" ]; then echo "--- $log"; tail -n 35 "$log"; fi
    done
    echo "=== ENDSNAP $1 ==="
}
echo "=== OBSERVE $mode ==="
sleep 8
snap first
sleep 12
snap auto
echo '=== PROBE auto ==='
sleep 12
snap last
echo '=== COMPLETE ==='
