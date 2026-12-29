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
    echo "=== DEVICE STATE $1 ==="
    cat /proc/fb /proc/mtd
    ls -l /dev/fb0 /dev/ubi_ctrl /dev/input/event0 /dev/user-gpio /ffs0/.phone.d
    for pid in $(pidof obiapp obid os2app polyupdater); do
        echo "PID $pid $(cat /proc/$pid/comm)"
        for tid in /proc/$pid/task/*; do
            echo "$tid $(cat $tid/comm) $(cat $tid/wchan)"
        done
        ls -l /proc/$pid/fd
    done
    echo "=== END DEVICE STATE $1 ==="
    echo "=== TRACE $1 ==="
    if [ -f /tmp/obi.start ]; then
        wc -l /tmp/obi.start
        tail -n 50 /tmp/obi.start
    fi
    if [ -f /scratch/reboot.log ]; then
        echo "reboot.log (up to 128 bytes)"
        hexdump -C -n 128 /scratch/reboot.log
    fi
    echo "=== END TRACE $1 ==="
    echo "=== UNIX $1 ==="
    cat /proc/net/unix
    echo "=== END UNIX $1 ==="
    echo "=== NETSTAT $1 ==="
    netstat -lntu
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
if [ -e /obi/obiapp ] && ! pidof obiapp >/dev/null && ! pidof strace >/dev/null; then
    echo 'B08-08 recheck without tracing'
    (cd /usr/local/root/obi && PATH=/obi/:$PATH TZ=PST ./obiapp; echo "B08-08 obiapp rc=$?") &
fi
sleep 18
snapshot middle2
echo "B08-08 PROBE 2"
sleep 23
snapshot late
echo "B08-08 PROBE 3"
echo "=== Paths ==="
ls -la /tmp /tmp/obi /ffs0 /ffs0/scratch /var/log /tmp/rfs0
echo "=== End paths ==="
sleep 26
snapshot final
echo "B08-08 PROBE 4"
sleep 12
echo "=== DMESG ==="
dmesg
echo "=== END DMESG ==="
echo "B08-08 FINISHED"
sleep 2
poweroff -f
