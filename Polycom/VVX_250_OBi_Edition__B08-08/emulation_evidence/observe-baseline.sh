#!/bin/sh
mode=$(cat /lab/mode)
snapshot() {
    echo
    echo "=== SYSTEM $1 ==="
    cat /proc/uptime
    cat /proc/version
    echo "PID 1: $(cat /proc/1/comm)"
    cat /proc/modules
    ifconfig -a
    route -n
    ps -ef
    echo "=== NETSTAT $1 ==="
    netstat -lntup
    echo "=== END NETSTAT $1 ==="
    for x in tcp tcp6 udp udp6; do echo "/proc/net/$x"; cat /proc/net/$x; done
    echo "=== END SYSTEM $1 ==="
}
sleep 6
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
snapshot boot
if [ "$mode" != baseline ] && [ ! -e /obi ] && ! pidof obiapp >/dev/null; then
    echo 'B08-08 fallback: invoking /etc/rcS.d/launchapp'
    /etc/rcS.d/launchapp &
fi
sleep 10
snapshot middle
echo "B08-08 PROBE 1"
sleep 12
snapshot late
echo "B08-08 PROBE 2"
sleep 9
echo "=== DMESG ==="
dmesg
echo "=== END DMESG ==="
echo "B08-08 FINISHED"
sleep 2
poweroff -f
