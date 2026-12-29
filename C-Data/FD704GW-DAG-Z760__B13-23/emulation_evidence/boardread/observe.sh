#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
snap() {
    echo
    echo "=== B13 $1 ==="
    cat /proc/uptime
    echo "=== NETSTAT $1 ==="
    netstat -lntup
    netstat -lnxp
    echo "=== ENDNET $1 ==="
    echo "=== PROBE $1 ==="
    ps | grep -v ' \['
    ifconfig -a
    cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
    ls -l /userconfig/cfg /var/run
}
sleep 5
echo "=== B13 early config files ==="
ls -la /tagparam /userconfig
snap early
sleep 17
snap init
ls -la /tagparam /userconfig
sleep 24
snap settled
if pidof pc >/dev/null && ! pidof httpd >/dev/null; then
    echo "=== B13 stock httpd in web directory ==="
    (cd /home/httpd && /bin/httpd; echo "B13 httpd returned $?") &
fi
sleep 17
snap final
sleep 7
echo "=== B13 DONE ==="
