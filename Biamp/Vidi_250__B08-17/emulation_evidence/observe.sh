#!/bin/sh
snapshot() {
    echo "== SNAPSHOT $1 =="
    cat /proc/uptime
    echo "== NETSTAT $1 =="
    netstat -lntup || netstat -lntu || netstat -an
    echo "== END NETSTAT =="
    for path in /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6; do
        echo "$path"
        cat "$path"
    done
    ps
    for name in ipcamera watchdog ipcmonitor httpd telnetd; do
        for p in $(pidof "$name"); do
            echo "$name pid=$p"
            grep -E '^(State|Threads|VmRSS):' /proc/$p/status
            cat /proc/$p/wchan
            echo
            # /proc/PID/fd entries are numeric. Retain the native socket lines.
            # shellcheck disable=SC2010
            ls -l /proc/$p/fd | grep 'socket:' || :
        done
    done
    ifconfig -a
    route -n
    echo "== END SNAPSHOT $1 =="
}
sleep 4
uname -a
cat /proc/cmdline
cat /proc/mounts
lsmod
ls -l /dev/mi* /dev/watchdog* /dev/mtd* /dev/video* /dev/ttyAMA0
ls -l /customer/ipcamera /config/modules/4.9.84/mi_sys.ko
snapshot 1
sleep 10
snapshot 2
sleep 17
snapshot 3
echo '== DMESG =='
dmesg
echo '== END DMESG =='
echo '== FINISHED =='
sleep 2
sync
poweroff -f
