#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
    echo "[B15] snapshot $1"
    cat /proc/uptime
    ps
    ifconfig -a
    echo "[B15] netstat $1"
    /lab/busybox netstat -lntue
    echo "[B15] done $1"
    echo "[B15] process socket inodes"
    for path in /proc/[0-9]*; do
        test -L "$path/exe" || continue
        test -d "$path/fd" || continue
        /lab/busybox ls -l "$path/fd/" 2>/dev/null | grep 'socket:\[' >/tmp/lab_socket_list || continue
        echo "$path $(cat "$path/comm")"
        cat /tmp/lab_socket_list
    done
    /lab/busybox brctl show
    /lab/busybox ip route
    for f in tcp tcp6 udp udp6; do echo "/proc/net/$f"; cat "/proc/net/$f"; done
    ls -l /var/run
}
sleep 9
cat /proc/version /proc/cmdline /proc/mounts
snapshot 1
sleep 20
snapshot 2
sleep 2
echo '[B15] check auto-start before manual anweb'
if /lab/busybox pidof anweb; then
    echo '[B15] already started by firmware'
else
    echo '[B15] starting /usr/sbin/anweb -D'
    /usr/sbin/anweb -D >/dev/console 2>&1 &
fi
sleep 12
snapshot 3
cat /proc/net/unix
cat /proc/modules
echo '[B15] syslog'
/usr/bin/logread | tail -180
echo '[B15] end'
