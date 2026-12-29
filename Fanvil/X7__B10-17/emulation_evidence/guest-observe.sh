#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
for n in 1 2 3 4; do
    sleep 12
    echo
    echo "=== SAMPLE $n ==="
    cat /proc/uptime
    echo "=== POSTDETECT ==="
    cat /var/run/postdetect
    echo "=== PS ==="
    ps
    echo "=== IFCONFIG ==="
    ifconfig -a
    echo "=== NETSTAT ==="
    netstat -lntup || netstat -an
    echo "=== MOUNTS ==="
    cat /proc/mounts
    echo "=== END SAMPLE $n ==="
done
