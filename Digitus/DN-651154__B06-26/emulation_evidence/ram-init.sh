#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/runos/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo 'B06-26 | Malta bootstrap'
uname -a
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
export LD_PRELOAD=/lab/nvram-ram.so
/lab/observe </dev/null >/dev/ttyS1 2>&1 &
echo 'B06-26 | exec /sbin/init'
exec /sbin/init
