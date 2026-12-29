#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs mdev /dev
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
echo "[lab] installing Malta NIC"
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
ifconfig lo 127.0.0.1 up
ip link set eth0 name br0
ifconfig br0 192.168.0.1 netmask 255.255.255.0 up
ifconfig -a
echo "[lab] observer active on ttyS1"
/lab/watch </dev/null >/dev/ttyS1 2>&1 &
echo "[lab] exec firmware /sbin/init"
exec /sbin/init
