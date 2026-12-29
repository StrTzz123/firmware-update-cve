#!/bin/sh
# initramfs bootstrap for the QEMU VM (lab only; the firmware's own boot scripts are left as shipped apart from the
# one demo.sh line noted in stage.sh). Runs as rdinit, brings up the virtio NIC and hands over to the vendor init.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/config
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo "=== B16-15 lab init (qemu-system-arm virt, Debian 6.1 kernel) ==="
uname -a
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do
    insmod /lab/$m.ko
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.1.179 netmask 255.255.255.0 up
mkdir -p /userdata/cfg /userdata/vdsp /userdata/etc/user /userdata/etc/default
echo "=== exec /sbin/init ==="
exec /sbin/init
