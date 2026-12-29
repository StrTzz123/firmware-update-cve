#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
report() {
    echo "=== B14 BEGIN $1 ==="
    shift
    "$@"
    echo "=== B14 END ==="
}
sockets() {
    for prog in mini_httpd uhttpd; do
        for pid in $(pidof "$prog"); do
            echo "$prog pid $pid"
            ls -l "/proc/$pid/fd" | grep 'socket:'
        done
    done
}
snapshot() {
    echo "B14: snapshot $1"
    cat /proc/uptime
    echo "PID 1: $(cat /proc/1/comm)"
    if [ -e /tmp/b14_rc_end ]; then echo 'B14: S99 marker present'; else echo 'B14: no S99 marker yet'; fi
    report "$1-interfaces" ifconfig -a
    report "$1-ps" ps w
    report "$1-netstat" netstat -lntup
    report "$1-sockets" sockets
    for tab in tcp tcp6 udp udp6; do
        report "$1-$tab" cat /proc/net/$tab
    done
}
later_stages() {
    after=0
    for s in /etc/rc.d/S*; do
        if [ "$s" = /etc/rc.d/S15maccheck ]; then after=1; continue; fi
        [ "$after" = 1 ] && [ -x "$s" ] || continue
        echo "B14: starting $s boot"
        "$s" boot
        echo "B14: returned $? from $s"
    done
    echo 'B14: supplementary sequence finished'
}
sleep 30
i=0
while ! pidof checkdev_agent >/dev/null && [ "$i" -lt 18 ]; do
    sleep 1
    i=$((i+1))
done
snapshot original
ls -l /dev/mtdblock5 /proc/mtd
if pidof checkdev_agent >/dev/null && [ ! -e /tmp/b14_rc_end ]; then
    echo 'B14: checkdev_agent still running, starting additional service scripts independently on ttyS1'
    later_stages </dev/null >/dev/ttyS1 2>&1 &
fi
i=0
while [ ! -e /tmp/b14_rc_end ] && [ "$i" -lt 70 ]; do
    sleep 1
    i=$((i+1))
done
sleep 7
snapshot services
if ! ifconfig -a | grep -q '192\.168\.188\.253'; then
    echo 'B14: no configured LAN address found, assigning on guest interface'
    target=eth0
    if [ -d /sys/class/net/br-lan ]; then target=br-lan; fi
    ifconfig lo 127.0.0.1 up
    ifconfig eth0 up
    ifconfig "$target" 192.168.188.253 netmask 255.255.255.0 up
fi
sleep 4
snapshot ready
echo 'B14: CURL READY'
sleep 18
snapshot late
report syslog logread
echo 'B14: FINISHED'
