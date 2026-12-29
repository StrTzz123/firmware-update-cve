#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '=== B11-22 pre-init, Malta modules ==='
/lab/util insmod /lab/mii.ko
/lab/util insmod /lab/pcnet32.ko
/lab/watch.sh &
echo '=== exec firmware /init ==='
exec /init
