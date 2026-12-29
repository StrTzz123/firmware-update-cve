#!/bin/sh
report() {
    echo "@@BEGIN-$1@@"
    cat /proc/uptime
    uname -a
    echo '-- PID 1 --'
    readlink /proc/1/exe
    tr '\000' ' ' </proc/1/cmdline
    echo
    echo '-- processes --'
    ps w
    echo '-- interfaces --'
    ifconfig -a
    echo '-- mounts --'
    cat /proc/mounts
    echo '-- generated config files --'
    ls -l /dev/port.conf /dev/https.conf /dev/onvif.conf /dev/fastcgi.socket* /customer/lighttpd/state/
    echo "-- netstat -lntup --"
    netstat -lntup || netstat -lntu
    echo '-- unix --'
    netstat -lx | grep -E 'lighttpd|fastcgi|dbus'
    echo "@@END-$1@@"
}
sleep 9
report EARLY
sleep 16
report MID
sleep 17
report FINAL
echo '@@DMESG@@'
dmesg
echo '@@END-DMESG@@'
echo '@@READY@@'
sleep 30
echo '@@STOP@@'
poweroff -f
