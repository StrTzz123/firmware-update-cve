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
    echo '=== NETWORK ==='
    ifconfig -a
    echo '=== NETSTAT ==='
    netstat -lntup
    echo '=== END NETSTAT ==='
    echo '=== PROCESSES ==='
    ps w
    echo '=== END PROCESSES ==='
    echo '=== END SNAPSHOT ==='
}
snapshot 1
for num in 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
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
