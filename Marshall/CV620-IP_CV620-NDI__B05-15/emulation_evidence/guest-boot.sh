#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '=== B05-15 guest bootstrap ==='
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/shm
for m in virtio_mmio failover net_failover virtio_net; do
  insmod "/lab/$m.ko" || /bin/busybox insmod "/lab/$m.ko"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
uname -a
cat /proc/cmdline
cat /proc/modules
ifconfig -a
ulimit -c 0
/bin/sh /lab/observe.sh </dev/null &
echo '=== exec /sbin/init ==='
exec /sbin/init
