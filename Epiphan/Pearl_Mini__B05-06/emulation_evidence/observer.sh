#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '<<<observer-start>>>'
readlink /proc/1/exe 2>/dev/null || :
sleep 3
for delay in 0 8 15 20 25 30 45; do
    sleep "$delay"
    echo '<<<state>>>'
    cat /proc/uptime
    uname -a
    cat /proc/1/comm
    cat /sys/class/dmi/id/board_name
    if test -f /var/run/sysinit.done; then echo 'sysinit.done present'; fi
    ls -l /sys/class/net
    ip addr show
    ip route show
    mount | grep -E ' on (/|/boot|/.tmpfs/.root) '
    echo '<<<end-state>>>'
    echo '<<<netstat>>>'
    netstat -lntup 2>&1 || netstat -lntu
    echo '<<<end-netstat>>>'
    echo '<<<initlog>>>'
    cat /var/log/init.log
    echo '<<<end-initlog>>>'
    echo '<<<services>>>'
    ps | grep -E '(^ *1 |httpd|ifplugd|dhcp|sshd|wamp|sysinit|avahi|afud|[s]upervise.sh|dbus-daemon)' | grep -v 'grep -E'
    echo '<<<end-services>>>'
    echo '<<<hardware>>>'
    tail -n 15 /var/log/fpga.log
    echo '<<<end-hardware>>>'
    echo '<<<sample-done>>>'
done
echo '<<<observer-finished>>>'
