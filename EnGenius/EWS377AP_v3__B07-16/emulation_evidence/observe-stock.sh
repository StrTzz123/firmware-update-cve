#!/bin/sh
export PATH=/sbin:/usr/sbin:/bin:/usr/bin
sleep 6
if [ -c /dev/vport0p1 ]; then
    exec >/dev/vport0p1 2>&1
else
    echo '[lab] Diagnostics on console'
fi
snapshot() {
    echo "=== SNAPSHOT $1 ==="
    cat /proc/uptime
    [ -f /lab/rc-complete ] && echo '[lab] END RC SEQUENCE'
    echo '=== NETWORK ==='
    ifconfig -a
    echo '=== NETSTAT ==='
    netstat -lntup
    echo '=== END NETSTAT ==='
    echo '=== PROCESSES ==='
    ps w
    echo '=== END PROCESSES ==='
    if [ "$1" -ge 6 ]; then
        echo '=== RECENT INIT AND WEB MESSAGES ==='
        logread 2>&1 | grep -E 'procd:|[Ll]ighttpd|/etc/rc.local|kmodloader|cannot mount|Unable to mount|sysinit: .*not found|sysinit: .*No such device|sysinit: .*No such file|sysinit: .*not supported|sysinit: .*failed|logread:' | tail -n 16
        echo '=== END MESSAGES ==='
    fi
    echo '=== END SNAPSHOT ==='
}
snapshot 1
num=1
while [ "$num" -lt 94 ]; do
    num=$((num+1))
    sleep 6
    if [ "$num" -ge 4 ] && ! ifconfig | grep -q '10.0.2.15'; then
        nic=eth0
        if [ -d /sys/class/net/br-lan/brif/eth0 ]; then nic=br-lan; fi
        echo "[lab] Adding local slirp address on $nic"
        ifconfig "$nic" up
        ifconfig "$nic:7" 10.0.2.15 netmask 255.255.255.0 up
    fi
    snapshot "$num"
done
