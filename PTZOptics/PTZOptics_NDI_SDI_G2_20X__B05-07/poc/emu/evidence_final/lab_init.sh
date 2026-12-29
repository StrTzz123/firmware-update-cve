#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "B05-07 lab init: vendor rootfs initramfs, only /home/arm_version_file added"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for mod in virtio_mmio failover net_failover virtio_net
do
    insmod "/lab/$mod.ko"
    echo "insmod $mod rc=$?"
done
umount /sys
umount /proc
: >/home/arm_version_file
echo "B05-07 lab init: exec /sbin/init"
exec /sbin/init
