#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export INITRAMFS=1
echo "[lab] mounting proc and sysfs for the Malta NICs"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in mii pcnet32; do
    insmod "/lab/$m.ko"
    echo "[lab] insmod $m rc=$?"
done
cat /proc/net/dev
umount /sys
umount /proc
/bin/sh /lab/observe </dev/null >/dev/ttyS1 2>&1 &
echo "[lab] exec original /sbin/init"
exec /sbin/init
