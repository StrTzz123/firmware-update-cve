#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo __B04_START__
uname -a
cat /proc/cmdline
cat /proc/uptime
cat /proc/mounts
ls -l /init /mnt/appmain /mnt/usbkey /mnt/linuxcom /usr/sbin/httpd
ls -l /dev/mmcblk0p1 /dev/ttyGS0 /dev/plat* /dev/fb0 /dev/event0 /dev/hiddev0
echo __B04_BEFORE__
ifconfig -a
ps
netstat -lntu
echo __B04_NETWORK__
for m in virtio_mmio failover net_failover virtio_net; do
  insmod /lab/$m.ko
  echo "insmod $m status=$?"
done
sleep 1
ifconfig lo up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
sleep 2
ifconfig -a
echo __B04_NETSTAT__
netstat -lntup
netstat -lntu
for f in /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6; do
  echo "$f"; cat "$f"
done
echo __B04_ENDNET__
ps
cat /proc/uptime
echo __B04_READY__
