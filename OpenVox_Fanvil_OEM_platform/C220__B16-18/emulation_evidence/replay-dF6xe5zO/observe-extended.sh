#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
for i in 1 2 3 4 5 6; do
    case $i in
        1) sleep 10 ;;
        2) sleep 9 ;;
        3) sleep 14 ;;
        4) sleep 30 ;;
        5) sleep 45 ;;
        6) sleep 16 ;;
    esac
    echo "=== SNAPSHOT $i ==="
    cat /proc/uptime
    uname -a
    ifconfig -a
    ps
    echo '=== boot, mount and network state ==='
    cat /proc/cmdline /proc/mounts
    route -n
    lsmod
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
