#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/program/bin
export LD_LIBRARY_PATH=/lib:/program/lib
snapshot() {
    echo "=== B11 STATE $1 BEGIN ==="
    cat /proc/uptime
    uname -a
    cat /proc/1/comm
    cat /.version
    if [ -e /tmp/eqtest ]; then cat /tmp/eqtest; else echo 'no /tmp/eqtest yet'; fi
    ps
    for name in init boardagent devmng core mmi_client daemon mongoose httpd; do
        pids=$(pidof "$name")
        echo "B11 pidof $name = $pids"
        for p in $pids; do
            ls -l /proc/$p/exe
            if [ "$name" = mongoose ]; then ls -l /proc/$p/fd; fi
        done
    done
    ifconfig -a
    cat /proc/mounts
    cat /proc/modules
    echo "=== B11 STATE $1 END ==="
    echo "=== B11 NET $1 BEGIN ==="
    echo '$ netstat -ln'
    netstat -ln
    for file in tcp tcp6 udp udp6; do
        echo "=== /proc/net/$file ==="
        cat /proc/net/$file
    done
    echo "=== B11 NET $1 END ==="
}
sleep 8
n=0
while [ ! -e /tmp/eqtest ] && [ "$n" -lt 24 ]; do
    sleep 1
    n=$((n+1))
done
sleep 3
snapshot start
echo '=== B11 PROBE NOW ==='
sleep 14
snapshot late
echo '=== B11 OBSERVATION DONE ==='
