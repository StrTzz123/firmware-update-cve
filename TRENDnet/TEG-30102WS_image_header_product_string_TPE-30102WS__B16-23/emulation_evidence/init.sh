#!/bin/sh
# PID 1 initially. Only supply Malta-specific devices/network, then enter Buildroot init.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '=== B16: Malta devices and network ==='
uname -a
insmod /mii.ko
insmod /pcnet32.ko
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
echo '=== B16: exec /sbin/init (firmware inittab + rcS) ==='
exec /sbin/init
