#!/bin/sh
# Inside the ARM guest only. Pass PID 1 on to the firmware BusyBox init.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
echo "[lab] early init: $(cat /lab/mode)"
for mod in virtio_mmio failover net_failover virtio_net virtio-rng virtio_console; do
    insmod /lab/$mod.ko || echo "[lab] insmod failed: $mod"
done
sleep 1
ls /dev/vport*; cat /proc/modules
ifconfig lo up
ifconfig eth0 192.168.76.10 netmask 255.255.255.0 up
case "$(cat /lab/mode)" in
    native|baseline) ;;
    *)
        echo "[lab] provide volatile configuration from firmware /etc (no flash)"
        mount -t tmpfs tmpfs /config
        cp -a /etc/. /config/
        ;;
esac
diag=/dev/vport0p1
if [ ! -c "$diag" ]; then diag=/dev/console; fi
echo "[lab] observer on $diag"
sh /lab/observe </dev/null >"$diag" 2>&1 &
echo "[lab] exec /sbin/init"
exec /sbin/init
