#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
report() {
    echo "=== B14 BEGIN $1 ==="
    shift
    "$@"
    echo "=== B14 END ==="
}
snapshot() {
    echo "B14: snapshot $1"
    cat /proc/uptime
    echo "PID 1: $(cat /proc/1/comm)"
    if [ -e /tmp/b14_rc_end ]; then echo 'B14: S99 chain reached end'; else echo 'B14: no S99 marker yet'; fi
    report "$1-interfaces" ifconfig -a
    report "$1-ps" ps w
    report "$1-netstat" netstat -lntup
    report "$1-tcp" cat /proc/net/tcp
    report "$1-udp" cat /proc/net/udp
}
sleep 18
snapshot early
i=0
while [ ! -e /tmp/b14_rc_end ] && [ "$i" -lt 35 ]; do
    sleep 1
    i=$((i+1))
done
sleep 4
snapshot original
if ! ifconfig -a | grep -q '192\.168\.188\.253'; then
    echo 'B14: no configured LAN address found, assigning on guest interface'
    target=eth0
    if [ -d /sys/class/net/br-lan ]; then target=br-lan; fi
    ifconfig lo 127.0.0.1 up
    ifconfig eth0 up
    ifconfig "$target" 192.168.188.253 netmask 255.255.255.0 up
fi
sleep 3
snapshot ready
echo 'B14: CURL READY'
sleep 15
snapshot late
report syslog logread
echo 'B14: FINISHED'
