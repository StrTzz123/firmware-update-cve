#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "B05-07 initramfs: $(cat /lab/mode)"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for mod in virtio_mmio failover net_failover virtio_net
do
    insmod "/lab/$mod.ko"
    echo "insmod $mod rc=$?"
done
cat /proc/net/dev
umount /sys
umount /proc
if [ "$(cat /lab/mode)" = "web" ]; then
    echo "LAB: using temporary /data, shipped Web defaults, empty onvif include and version marker"
    mount -t tmpfs tmpfs /data
    for conf in port.conf https.conf system.conf netport.conf passwd.conf
    do
        cp "/home/conf_backup/$conf" "/data/$conf"
    done
    cp /home/lighttpd/certs/server.pem /data/server.pem
    : >/data/onvif.conf
    : >/home/arm_version_file
fi
if [ "$(cat /lab/mode)" = "minimal" ]; then
    echo "LAB: only creating the empty version marker, leaving /data empty"
    : >/home/arm_version_file
fi
/bin/sh /lab/observe.sh </dev/null >/dev/console 2>&1 &
echo "B05-07: exec /sbin/init"
exec /sbin/init
