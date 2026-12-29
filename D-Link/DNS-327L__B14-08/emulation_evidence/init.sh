#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/bin:/usr/local/sbin
ulimit -c 0
busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '=== B14-08 early init ==='
busybox mount -t proc proc /proc
busybox mount -t sysfs sysfs /sys
uname -a
for k in virtio_mmio failover net_failover virtio_net; do
  /usr/local/modules/bin/insmod /lab/$k.ko
  echo "insmod $k rc=$?"
done
ifconfig lo 127.0.0.1 up
/usr/local/modules/sbin/ip link set eth0 name egiga0
ifconfig egiga0 10.0.2.15 netmask 255.255.255.0 up
ifconfig -a
busybox umount /sys
busybox umount /proc
/bin/sh /lab/observe.sh &
echo '=== B14-08 exec /sbin/init ==='
exec /sbin/init
