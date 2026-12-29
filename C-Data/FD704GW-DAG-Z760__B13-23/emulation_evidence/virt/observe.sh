#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
snap() {
    echo
    echo "=== B13 $1 ==="
    cat /proc/uptime
    uname -a
    echo "-- process list --"
    ps
    echo "-- network --"
    ifconfig -a
    echo "=== NETSTAT $1 ==="
    netstat -lntup
    netstat -lnxp
    echo "=== ENDNET $1 ==="
    cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
    echo "-- filesystems and modules --"
    cat /proc/mounts /proc/mtd /proc/modules
    ls -l /userconfig/cfg /var/run
    echo "=== PROBE $1 ==="
}
sleep 9
snap init
sleep 13
snap settled
if ! pidof httpd >/dev/null; then
    echo "=== B13 additional stock /bin/httpd launch ==="
    (cd /; /bin/httpd; echo "B13 httpd returned $?") &
fi
sleep 8
snap manual
sleep 10
echo "=== B13 DONE ==="
