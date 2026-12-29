#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "[LAB] monitor $(cat /lab/mode)"
uname -a
mode=$(cat /lab/mode)
sleep 2
if [ "$mode" = native ]; then
    /sbin/insmod /lab/mii.ko
    /sbin/insmod /lab/pcnet32.ko
else
    echo "" > /proc/sys/kernel/modprobe
    /sbin/insmod /lib/modules/4.19.0-21-4kc-malta/mii.ko
    /sbin/insmod /lib/modules/4.19.0-21-4kc-malta/pcnet32.ko
    cat /proc/modules
fi
sleep 1
ifconfig lo up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
delays="1 8 12 16 20"
if [ "$mode" = net ]; then
    delays="1 6 10 20 25 25 25 25"
    ( sleep 3
      if ! pidof goahead; then
          echo "[LAB] explicit start of /usr/sbin/goahead during rcS"
          /usr/sbin/goahead
          echo "[LAB] goahead exit=$?"
      fi
    ) >/dev/console 2>&1 &
fi
for delay in $delays; do
    sleep "$delay"
    if [ "$mode" != native ]; then
        if ! ifconfig eth0 | grep -q "10.0.2.15"; then
            echo "[LAB] reapply eth0"
            ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
        fi
    fi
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
