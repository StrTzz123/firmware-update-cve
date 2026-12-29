#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '=== LAB: Malta pre-init (substitute 4.19 kernel; vendor init/rcS/daemons run unmodified) ==='
mount -t devtmpfs devtmpfs /dev
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
if [ ! -e /dev/mtdblock0 ]; then
    echo '=== LAB: blank RAM file /dev/mtdblock0 (16 MiB) standing in for the config/kernel partition ==='
    dd if=/dev/zero of=/dev/mtdblock0 bs=65536 count=256
fi
echo '=== LAB: exec /bin/init ==='
exec /bin/init
