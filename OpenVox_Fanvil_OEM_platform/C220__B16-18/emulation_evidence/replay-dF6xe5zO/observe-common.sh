#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
for i in 1 2 3 4 5; do
    case $i in
        1) sleep 7 ;;
        2) sleep 4 ;;
        3) sleep 8 ;;
        4) sleep 15 ;;
        5) sleep 18 ;;
    esac
    echo "=== SNAPSHOT $i ==="
    cat /proc/uptime
    uname -a
    ifconfig -a
    ps
    echo 'sys.screen.resolution.ratio'
    prop_get sys.screen.resolution.ratio
    echo 'sys.product.softwareVersion'
    prop_get sys.product.softwareVersion
    ls -l /dev/socket /dev/fb* /dev/mi* /dev/mtd* /userdata/cores
    cat /proc/net/unix | grep -E 'property_service|/dev/socket'
    netstat -lntup > /tmp/lab-ports 2>&1
    echo "=== NETSTAT $i ==="
    cat /tmp/lab-ports
    echo "=== END NETSTAT $i ==="
    cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
    echo "=== END SNAPSHOT $i ==="
done
