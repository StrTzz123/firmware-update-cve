#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
    echo
    echo "=== B04 SNAP $1 ==="
    cat /proc/uptime
    uname -a
    ps
    ifconfig -a
    route -n
    echo "=== B04 NET $1 ==="
    netstat -lntup || netstat -lntu
    for t in tcp tcp6 udp udp6; do
        echo "/proc/net/$t"
        cat "/proc/net/$t"
    done
    echo "=== B04 END $1 ==="
}
sleep 12
snapshot early
echo '[B04] vendor middleware state after boot'
cat /tmp/stateofmware
echo
ls -l /tmp/manuinfo /tmp/libsns.so /config/config_a.xml /config/default_cfg.xml /config/device_cap.xml /dev/ubi_ctrl /dev/mtd0 /dev/gpio /dev/mmz_userdev
if ! pidof mwareserver && ! pidof maintain && ! pidof cfgtool && ! pidof daemon; then
    echo '[B04] manual middleware start after no vendor app observed'
    /bin/sh -x /program/bin/mware_init.sh &
fi
sleep 12
snapshot mid
echo '[B04] state after middle snapshot'
cat /tmp/stateofmware
echo
if ! pidof mwareserver && ! pidof cfgtool; then
    echo '[B04] one direct foreground diagnostic run in subshell after absent mwareserver'
    (
        cd /program/lib || exit
        export PATH=$PATH:/program/bin:/tmp/bin LD_LIBRARY_PATH=/program/lib
        /program/bin/mwareserver
        echo "[B04] manual mwareserver exit=$?"
    ) &
fi
sleep 17
echo '[B04] final middleware state'
cat /tmp/stateofmware
echo
dmesg | tail -n 12
snapshot final
echo '=== B04 READY ==='
