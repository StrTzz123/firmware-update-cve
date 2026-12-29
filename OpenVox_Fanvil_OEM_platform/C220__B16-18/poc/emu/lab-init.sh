#!/bin/sh
# rdinit of the lab initramfs: load the virtio modules of the generic kernel, bring up the NIC, then
# hand control to the vendor /sbin/init (BusyBox init -> rcS -> etc/init.d/sigmastar_init.sh).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "=== B16-18 lab: ARM virt early init ==="
for name in virtio_mmio failover net_failover virtio_net virtio-rng; do
    insmod /lab/$name.ko && echo "loaded $name"
done
[ -c /dev/null ] || mknod /dev/null c 1 3
ifconfig lo up
ifconfig eth0 192.168.1.179 netmask 255.255.255.0 up
echo "=== B16-18 lab: exec /sbin/init ==="
exec /sbin/init
