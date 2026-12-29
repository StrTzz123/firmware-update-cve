#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /opt/sldata/bundles
target=$(cat /lab/target)
echo "B08-24 $target /lab/start"
uname -a
if [ "$target" = virt ]; then
  for m in virtio_mmio failover net_failover virtio_net virtio-rng virtio_console; do
    insmod /lab/$m.ko
  done
  ip link set eth0 name lan1
fi
ip link show
/lab/watch </dev/null >/dev/console 2>&1 &
echo 'B08-24 exec firmware /sbin/init'
exec /sbin/init
