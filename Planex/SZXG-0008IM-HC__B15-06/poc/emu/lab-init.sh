#!/bin/sh
# B15-06: PID 1 of the lab initramfs. Brings up the QEMU Malta NIC and /dev/shm (the vendor config
# library uses POSIX shared memory), starts the observer and then hands control to the firmware's
# own /init (busybox init -> /etc/inittab -> /etc/rc), unmodified.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
exec </dev/console >/dev/console 2>&1
echo "=== B15-06 lab init (PID 1) ==="
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
ifconfig lo 127.0.0.1 up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
mkdir -p /dev/shm
mount -t tmpfs tmpfs /dev/shm
/lab/observe </dev/null >/dev/console 2>&1 &
for f in sqfs.img modsqfs.img; do mv /$f /lab/$f; done   # /etc/rc loop-mounts them; the expanded trees are bind-mounted instead
mount -o bind /lab/sqfs /sqfs
mount -o bind /lab/modsqfs /modsqfs
echo "=== exec firmware /init ==="
exec /init
