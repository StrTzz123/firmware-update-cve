#!/bin/sh
# Lab init for the QEMU Malta boot of the B04-08 rootfs (rdinit=/lab/start).
# The firmware targets an AR71xx board with a Linux 4.9 kernel; the substitute
# 4.19 Malta kernel needs its own PCnet NIC drivers and the bridge stack, so they
# are loaded here (the netfilter modules are loaded later by the vendor's own
# kmodloader from /etc/modules.d).  Nothing under the vendor rootfs is patched:
# after the insmod calls the ORIGINAL /sbin/init (procd) is executed and runs the
# unmodified /etc/rc.d boot sequence.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export INITRAMFS=1
MODDIR=/lib/modules/4.19.0-21-4kc-malta
echo "[lab] mounting proc and sysfs for the Malta NICs"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in mii pcnet32 llc stp bridge; do
    insmod "$MODDIR/$m.ko"
    echo "[lab] insmod $m rc=$?"
done
umount /sys
umount /proc
/bin/sh /lab/observe </dev/null >/dev/ttyS1 2>&1 &
echo "[lab] exec original /sbin/init"
exec /sbin/init
