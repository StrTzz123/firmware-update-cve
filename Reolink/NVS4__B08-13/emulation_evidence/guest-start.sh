#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
[ -c /dev/console ] || mknod /dev/console c 5 1
[ -c /dev/null ] || mknod /dev/null c 1 3
exec </dev/console >/dev/console 2>&1
echo "[LAB] preparing virtio and diagnostics"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in virtio_mmio failover net_failover virtio_net virtio_console virtio-rng; do
 insmod "/lab/$m.ko" || echo "[LAB] module failed: $m"
done
sleep 1
for d in /sys/class/virtio-ports/vport*p*/dev; do
 if [ -r "$d" ]; then
  n=$(cat "$d")
  mknod /lab/diag c ${n%:*} ${n#*:}
  break
 fi
done
ifconfig eth0 192.168.76.10 netmask 255.255.255.0 up
ifconfig lo up
umount /sys
umount /proc
if [ -c /lab/diag ]; then
 /lab/observe </dev/null >/lab/diag 2>&1 &
else
 echo "[LAB] virtio diagnostics unavailable"
 /lab/observe </dev/null &
fi
echo "[LAB] exec firmware /init"
exec /init
