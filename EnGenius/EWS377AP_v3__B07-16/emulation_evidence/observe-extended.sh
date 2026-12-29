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
for num in 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 54 55 56; do
    sleep 6
    if [ "$num" -ge 4 ] && ! ifconfig | grep -q '10.0.2.15'; then
        nic=eth0
        if [ -d /sys/class/net/br-lan/brif/eth0 ]; then nic=br-lan; fi
        echo "[lab] Adding local slirp address on $nic"
        ifconfig "$nic" up
        ifconfig "$nic:7" 10.0.2.15 netmask 255.255.255.0 up
    fi
    if [ "$num" = 33 ] && ! pidof lighttpd >/dev/null 2>&1 && ! netstat -lnt | grep -q ':80 '; then
        echo '[lab] No listener on 80 and no lighttpd process. Requesting /etc/init.d/lighttpd start'
        /etc/init.d/lighttpd start
        echo "[lab] lighttpd start rc=$?"
    fi
    snapshot "$num"
done
