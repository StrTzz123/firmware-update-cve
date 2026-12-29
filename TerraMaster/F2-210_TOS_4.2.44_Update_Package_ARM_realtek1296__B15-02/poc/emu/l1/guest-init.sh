#!/bin/sh
# /init of the PoC ramdisk (after the Codex B15-02 boot recipe): prepare mounts, then hand over
# to the firmware's own /sbin/init (procd). The PoC runs in the background and logs to the console.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export INITRAMFS=1
echo '=== B15 initramfs shim ==='
for f in passwd group .default.sys config/system base/nasdb TZ localtime mtab fstab resolv.conf; do
    if [ ! -e "/etc/$f" ] && [ ! -L "/etc/$f" ]; then
        cp -a "/etc.default/$f" "/etc/$f"
    fi
done
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts /dev/shm /var/run /var/log /var/lock /tmp /etc/sc.d
chmod 1777 /tmp
for mod in virtio_mmio failover net_failover virtio_net; do
    insmod "/lab/$mod.ko"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
/lab/poc.sh &
echo '=== B15 exec /sbin/init ==='
exec /sbin/init
