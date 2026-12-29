#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo 'B14: Malta initramfs, loading network modules'
insmod /b14/mii.ko
insmod /b14/pcnet32.ko
/b14/observe </dev/null >/dev/console 2>&1 &
echo 'B14: exec /etc/preinit'
exec /etc/preinit
