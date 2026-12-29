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
    ls -l /sys/class/net/br0/brif
    /lab/busybox ip route
    for f in tcp tcp6 udp udp6; do echo "/proc/net/$f"; cat "/proc/net/$f"; done
    ls -l /var/run
}
sleep 14
cat /proc/version /proc/cmdline /proc/mounts
snapshot 1
tries=0
while [ "$tries" -lt 40 ]; do
    if [ -d /sys/class/net/br0/brif/eth2.1 ]; then
        echo '[B15] attaching unnumbered eth0 to vendor LAN bridge br0'
        brctl addif br0 eth0
        break
    fi
    tries=$((tries+1))
    sleep 1
done
sleep 16
snapshot 2
sleep 18
snapshot 3
cat /proc/net/unix
cat /proc/modules
echo '[B15] syslog'
/usr/bin/logread | tail -180
echo '[B15] end'
