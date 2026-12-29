#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
echo '[LAB] loaded external initramfs'
/bin/insmod /lab/mii.ko
/bin/insmod /lab/pcnet32.ko
/bin/ifconfig eth0 192.168.0.15 netmask 255.255.255.0 up
/bin/sh /lab/observe </dev/null >/dev/console 2>&1 &
echo '[LAB] exec original /init'
exec /init
