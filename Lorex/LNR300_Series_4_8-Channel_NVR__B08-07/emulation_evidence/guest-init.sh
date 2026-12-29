#!/bin/sh
export HOME=/ PATH=/bin:/sbin:/home/hik:/home/app:/opt/dvrCmd
echo '[lab] early init on ARM virt'
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for module in failover net_failover virtio_mmio virtio_net virtio-rng; do
  echo "[lab] loading $module"
  insmod /lab/$module.ko
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.15 netmask 255.255.255.0 up
ifconfig -a
cat /proc/modules
umount /sys
umount /proc
/bin/sh /lab/observe </dev/null >/dev/console 2>&1 &
echo '[lab] exec vendor /bin/init'
exec /bin/init
