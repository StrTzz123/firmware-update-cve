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
B=/lab/view
for t in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    [ -e /lab/board-ready ] && break
    sleep 2
done
sleep 12
snap init
sleep 15
snap settled
if [ -f /lab/board-ready ]; then
    if ! pidof httpd >/dev/null; then
        echo "=== B13 stock httpd from / ==="
        (chroot "$B" /bin/httpd; echo "B13 httpd returned $?") &
    fi
    sleep 10
    snap manual
    if ! pidof httpd >/dev/null; then
        echo "=== B13 stock httpd from /home/httpd ==="
        (chroot "$B" /bin/sh -c 'cd /home/httpd && exec /bin/httpd'; echo "B13 httpd from home returned $?") &
    fi
    sleep 9
    snap home
    if ! pidof httpds >/dev/null; then
        echo "=== B13 stock httpds from /home/httpd ==="
        (chroot "$B" /bin/sh -c 'cd /home/httpd && exec /bin/httpds'; echo "B13 httpds returned $?") &
    fi
fi
sleep 15
snap final
sleep 8
echo "=== B13 DONE ==="
