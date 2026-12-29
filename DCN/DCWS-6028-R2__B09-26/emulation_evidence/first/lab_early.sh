#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
observe_lab() {
    sleep 2
    echo LAB_OBSERVER
    uname -a
    ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
    cat /proc/mtd
    cat /proc/mounts
    for wait_s in 2 6 10 10 10 15 15; do
        sleep "$wait_s"
        echo LAB_PS_BEGIN
        cat /proc/uptime
        ps
        ls -l /nos /nos.lzma /nos_console /mnt/flash
        echo LAB_PS_END
        echo LAB_NET_BEGIN
        cat /proc/uptime
        ifconfig -a
        netstat -lntup || netstat -ln
        for f in tcp tcp6 udp udp6; do echo "/proc/net/$f"; cat /proc/net/$f; done
        echo LAB_NET_END
    done
    echo LAB_DMESG_BEGIN
    dmesg
    echo LAB_DMESG_END
}
observe_lab </dev/null >/dev/console 2>&1 &
exec /init
