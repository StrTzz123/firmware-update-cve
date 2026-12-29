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
sleep 7
snapshot early
echo '[B04] lab sensor selection, vendor init.sh GZ_TEST branch'
ln -sf /program/lib/libsns_imx290.so /tmp/libsns.so
ls -l /tmp/libsns.so /program/lib/libsns.so
echo '[B04] manufacturer label and runtime paths'
ls -l /dev/ubi_ctrl /dev/mtd* /tmp/manuinfo /tmp/bin/update /proc/driver/producttype /proc/driver/boardname /proc/driver/gpiodev_info
/program/bin/manuinfotool get PROTOTYPE_NAME
echo "[B04] manuinfotool rc=$?"
echo '[B04] loading middleware libraries'
LD_LIBRARY_PATH=/program/lib /lib/ld-linux.so.3 --list /program/bin/mwareserver
echo "[B04] loader rc=$?"
echo '[B04] explicit launch of vendor mware_init.sh'
(
   /bin/sh -x /program/bin/mware_init.sh
   echo "[B04] mware_init.sh rc=$?"
) &
sleep 8
echo '[B04] application state'
ls -l /config /tmp/stateofmware /tmp/bin/update
sleep 5
snapshot mid
sleep 20
snapshot final
echo '=== B04 READY ==='
