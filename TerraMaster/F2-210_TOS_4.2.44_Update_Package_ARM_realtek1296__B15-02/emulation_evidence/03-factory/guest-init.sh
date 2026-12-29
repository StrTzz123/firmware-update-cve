#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export INITRAMFS=1
echo '=== B15 initramfs shim ==='
# Rehydrate missing runtime files from the firmware's own factory tree.
for f in passwd group .default.sys config/system base/nasdb TZ localtime mtab fstab resolv.conf; do
    if [ ! -e "/etc/$f" ] && [ ! -L "/etc/$f" ]; then
        cp -a "/etc.default/$f" "/etc/$f"
        echo "factory /etc/$f rc=$?"
    fi
done
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts /dev/shm /var/run /var/log /var/lock /tmp
chmod 1777 /tmp
for mod in virtio_mmio failover net_failover virtio_net; do
    insmod "/lab/$mod.ko"
    echo "insmod $mod rc=$?"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
/lab/observe </dev/null >/dev/console 2>&1 &
echo '=== B15 exec /sbin/init ==='
exec /sbin/init
