#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
echo "LAB: root block device" 
cat /proc/partitions
if [ -b /dev/mmcblk0p2 ] && [ ! -b /dev/mmcblk1p2 ]; then
  echo "LAB: mapping QEMU mmcblk0 names to firmware mmcblk1 in devtmpfs"
  for tail in "" p2 p3 p5; do ln -s /dev/mmcblk0$tail /dev/mmcblk1$tail; done
fi
if [ -c /dev/ttyS1 ]; then
  stty -F /dev/ttyS1 115200 raw -echo
  /lab-observe </dev/null >/dev/ttyS1 2>&1 &
else
  /lab-observe </dev/null >/dev/console 2>&1 &
fi
echo "LAB: exec /sbin/init"
exec /sbin/init
