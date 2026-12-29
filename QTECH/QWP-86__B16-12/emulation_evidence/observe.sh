#!/bin/sh
# Runs in the guest under rcS. Only collects diagnostics on the serial console.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
(
    for delay in 5 12 22 45 78 50 45; do
        sleep "$delay"
        read up rest </proc/uptime
        echo "==B16 SNAP $up=="
        uname -a
        cat /tmp/sysinfo/board_name
        cat /proc/1/comm
        ls -l /proc/mtd /dev/mtd* /sys/class/mtd /dev/ubi*
        echo "==B16 NET=="
        netstat -lntup
        echo "==B16 ENDNET=="
        echo "==B16 ADDR=="
        ip addr show
        ip route show
        echo "==B16 ENDADDR=="
        echo "==B16 PROC=="
        ps w
        echo "==B16 ENDPROC=="
        echo "==B16 BOARD=="
        ubus -t 3 call system board
        echo "==B16 ENDBOARD=="
        if [ "$delay" = 22 ] || [ "$delay" = 78 ] || [ "$delay" = 50 ]; then
            echo "==B16 DMESG=="
            dmesg
            echo "==B16 ENDDMESG=="
            echo "==B16 LOGREAD=="
            logread | tail -n 250
            echo "==B16 ENDLOGREAD=="
        fi
        echo "==B16 ENDSNAP=="
    done
) </dev/null >/dev/console 2>&1 &
exit 0
