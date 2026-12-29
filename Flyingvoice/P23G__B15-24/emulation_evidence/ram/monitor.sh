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
if [ "$mode" = compat ] || [ "$mode" = board ] || [ "$mode" = web ] || [ "$mode" = diag ] || [ "$mode" = ram ]; then
    delays="1 10 15 18 20 13 11 13 16"
    if [ "$mode" = web ] || [ "$mode" = diag ] || [ "$mode" = ram ]; then delays="1 10 5 4 4 6 15 20 15 10 12 14"; fi
    (
        count=0
        while [ ! -S /var/run/ubus/ubus.sock ] && [ "$count" -lt 50 ]; do
            sleep 1
            count=$((count+1))
        done
        echo "[LAB] ubus before"
        ls -ld /etc/passwd /etc/group /var/run/ubus/ubus.sock
        ubus -t 3 list
        echo "[LAB] before rc=$?"
        if [ ! -e /etc/passwd ]; then echo 'root:!:0:0:Lab:/:/bin/false' > /etc/passwd; fi
        if [ ! -e /etc/group ]; then echo 'root:x:0:' > /etc/group; fi
        echo "[LAB] ubus after"
        ubus -t 3 list
        echo "[LAB] after rc=$?"
        if ! pidof goahead; then
            echo "[LAB] start /usr/sbin/goahead after ubus test"
            if [ "$mode" = board ] || [ "$mode" = web ] || [ "$mode" = diag ] || [ "$mode" = ram ]; then export LD_PRELOAD=/lab/board.so; fi
            /usr/sbin/goahead >/lab/startup.txt 2>&1
            ret=$?
            echo "[LAB] early goahead exit=$ret"
        fi
    ) &
fi
for delay in $delays; do
    sleep "$delay"
    if [ "$mode" != native ]; then
        if ! ifconfig eth0 | grep -q "10.0.2.15"; then
            echo "[LAB] reapply eth0"
            ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
        fi
    fi
    if [ -f /lab/startup.txt ] && [ ! -e /lab/dumped ] && [ "$delay" = 6 ]; then
        echo "[LAB] startup begin"
        cat /lab/startup.txt
        echo "[LAB] startup end"
        touch /lab/dumped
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
