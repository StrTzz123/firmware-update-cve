#!/bin/sh
# B11-22: PID 1 of the lab initramfs. Loads the QEMU Malta NIC drivers and /dev/shm, starts the observer
# and then hands control to the firmware's own /init (busybox init -> /etc/inittab -> /etc/rc), unmodified.
# The expanded /sqfs and /modsqfs trees are already part of the initramfs (the firmware's loop mount of
# sqfs.img needs the board's MTD block devices, which the Malta machine does not have).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
exec </dev/console >/dev/console 2>&1
echo "=== B11-22 lab init (PID 1) ==="
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
mkdir -p /dev/shm
mount -t tmpfs tmpfs /dev/shm
/lab/observe </dev/null >/dev/console 2>&1 &
echo "=== exec firmware /init ==="
exec /init
