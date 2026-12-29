#!/bin/sh
# B06-16 lab init (rdinit=/lab/start), same steps as the Codex boot recipe:
# bring up the emulated PCnet NIC, start a read-only observer on ttyS1, hand PID 1 to the vendor /sbin/init.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
exec </dev/console >/dev/console 2>&1
echo "[lab] preparing the Malta PCnet NIC"
mount -t proc proc /proc
/sbin/insmod /lab/mii.ko
/sbin/insmod /lab/pcnet32.ko
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.1.1 netmask 255.255.255.0 up
ifconfig eth0
umount /proc
/bin/sh /lab/observe </dev/null >/dev/ttyS1 2>&1 &
echo "[lab] exec /sbin/init"
exec /sbin/init
