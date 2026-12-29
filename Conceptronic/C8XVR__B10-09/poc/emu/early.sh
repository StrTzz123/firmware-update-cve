#!/bin/sh
# Lab entry point (rdinit=/lab/early): mounts /proc, starts the observer next to the vendor init,
# then hands PID 1 to the unmodified vendor /sbin/init (busybox init -> /etc/inittab -> /etc/init.d/rcS).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "=== LAB: early.sh, handing over to vendor /sbin/init ==="
mount -t proc proc /proc
cat /proc/version
cat /proc/cmdline
umount /proc
/bin/sh /lab/observe &
exec /sbin/init
