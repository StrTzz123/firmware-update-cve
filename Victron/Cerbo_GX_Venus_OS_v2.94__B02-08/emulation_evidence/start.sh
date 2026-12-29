#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for m in virtio_mmio failover net_failover virtio_net virtio_console virtio-rng; do
  insmod "/lab/$m.ko" || echo "LAB: module $m failed"
done
mkdir -p /dev/pts /dev/shm
# Keep the packaged /data skeleton and use a fresh volatile filesystem for this boot.
mkdir /lab/seed
cp -a /data/. /lab/seed/
mount -t tmpfs -o size=128m tmpfs /data && cp -a /lab/seed/. /data/
ip link set lo up
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
ls -l /dev/vport* || :
if [ -c /dev/vport0p1 ]; then
  /lab/observe </dev/null >/dev/vport0p1 2>&1 &
else
  /lab/observe </dev/null >/dev/console 2>&1 &
fi
echo "LAB: exec firmware /sbin/init"
exec /sbin/init
