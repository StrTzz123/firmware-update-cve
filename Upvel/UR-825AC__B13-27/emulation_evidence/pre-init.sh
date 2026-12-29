#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '=== LAB: Malta pre-init ==='
mount -t devtmpfs devtmpfs /dev
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
if [ ! -e /dev/mtdblock0 ]; then
    echo '=== LAB: blank RAM file /dev/mtdblock0 (16 MiB) ==='
    dd if=/dev/zero of=/dev/mtdblock0 bs=65536 count=256
fi
(
  sleep 40
  if [ ! -e /lab/done ]; then
    echo '=== LAB: delayed snapshot ==='
    ifconfig -a
    /lab/gueststat
  fi
) </dev/null >/dev/console 2>&1 &
echo '=== LAB: exec /bin/init ==='
exec /bin/init
