#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
observe_lab() {
    sleep 3
    echo LAB_OBSERVER
    uname -a
    ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
    cat /proc/mtd
    cat /proc/mounts
    for wait_s in 2 7 9 8 10 12 13 14 15 15; do
        sleep "$wait_s"
        echo LAB_PS_BEGIN
        cat /proc/uptime
        ps
        for pid in $(pidof nos); do
            echo LAB_NOS_STATUS "$pid"
            grep -E '^(Name|State|Pid|PPid|Threads|VmRSS):' "/proc/$pid/status"
        done
        ls -l /nos /nos.lzma /nos_console /mnt/flash
        echo LAB_PS_END
        echo LAB_NET_BEGIN
        cat /proc/uptime
        ifconfig -a
        netstat -lntu
        for f in tcp tcp6 udp udp6; do echo "/proc/net/$f"; cat /proc/net/$f; done
        echo LAB_NET_END
        if [ "$wait_s" = 12 ]; then
            echo LAB_STORAGE
            cat /proc/mounts
            cat /proc/modules
            ls -l /dev/ttyS0 /dev/ttyAMA0 /dev/cpld /dev/reservedramdrv /dev/linux-user-bde
        fi
    done
    echo LAB_DMESG_BEGIN
    dmesg
    echo LAB_DMESG_END
}
observe_lab </dev/null >/dev/console 2>&1 &
exec /init
