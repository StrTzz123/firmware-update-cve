#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
for i in 1 2 3; do
    case $i in
        1) sleep 6 ;;
        2) sleep 6
           if [ ! -e /lab/normal ] && ! pidof httpd >/dev/null; then
               echo "=== lab manual launch: /usr/sbin/httpd -f -p 80 -h /webroot ==="
               /usr/sbin/httpd -f -p 80 -h /webroot &
           fi
           sleep 4 ;;
        3) sleep 16 ;;
    esac
    echo "=== SNAPSHOT $i ==="
    cat /proc/uptime
    uname -a
    ifconfig -a
    ps w
    echo "=== NETSTAT $i ==="
    netstat -lntup
    echo "=== END NETSTAT $i ==="
    cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
    echo "=== END SNAPSHOT $i ==="
done
