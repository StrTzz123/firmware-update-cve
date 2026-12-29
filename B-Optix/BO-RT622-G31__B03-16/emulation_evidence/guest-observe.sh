#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
sleep 3
if [ -c /dev/hvc0 ]; then exec > /dev/hvc0 2>&1; fi
echo '=== observer ==='
uname -a
cat /proc/cmdline
cat /proc/modules
for n in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
    echo "=== sample $n ==="
    cat /proc/uptime
    cat /tmp/sysinfo/board_name
    echo '=== network ==='
    ip -brief link
    ip -brief address || ifconfig -a
    ip route
    echo '=== netstat ==='
    netstat -lnptu
    echo '=== processes ==='
    ps w
    echo '=== end ==='
    case "$n" in
        6|9|12|15|18|21|24|27|30)
            echo '=== system ==='
            ubus call system board
            ubus call network.interface.lan status
            echo '=== logread ==='
            logread
            echo '=== logend ==='
        ;;
    esac
    sleep 5
done
