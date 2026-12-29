#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
for i in 1 2 3; do
    case $i in
        1) sleep 6 ;;
        2) sleep 10 ;;
        3) sleep 16 ;;
    esac
    echo "=== SNAPSHOT $i ==="
    cat /proc/uptime
    uname -a
    ifconfig -a
    ps
    ls -l /dev/socket /dev/fb* /dev/mi* /dev/mtd* /userdata/cores
    cat /proc/net/unix | grep -E 'property_service|/dev/socket'
    for proc in /proc/[0-9]*/comm; do
        case "$(cat "$proc" 2>/dev/null)" in
            XGUI|post|xprop_srv|callManager|xui_damon.sh|init) echo "$proc"; cat "$proc" "${proc%/*}/wchan"; echo ;;
        esac
    done
    echo "=== NETSTAT $i ==="
    netstat -lntup
    echo "=== END NETSTAT $i ==="
    cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
    echo "=== END SNAPSHOT $i ==="
done
