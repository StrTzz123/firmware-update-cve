#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "[LAB] monitor $(cat /lab/mode)"
uname -a
sleep 2
/sbin/insmod /lab/mii.ko
/sbin/insmod /lab/pcnet32.ko
sleep 1
ifconfig lo up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
for delay in 1 8 12 16 20; do
    sleep "$delay"
    echo "=== snapshot $(cat /proc/uptime) ==="
    if [ -f /lab/done ]; then echo "sysinit returned"; fi
    ifconfig -a
    ps
    echo "=== netstat begin ==="
    netstat -lntup || netstat -lntu
    echo "=== netstat end ==="
    for tab in tcp tcp6 udp udp6; do echo "--- $tab"; cat /proc/net/$tab; done
    echo "[LAB] snapshot complete"
done
echo "[LAB] finished"
