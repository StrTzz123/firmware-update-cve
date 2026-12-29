#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo "B10-20: loading QEMU virt devices for original /init"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
moddir=/lib/modules/$(uname -r)
mkdir -p "$moddir"
cp /lab/*.ko "$moddir/"
for module in virtio_mmio virtio-rng virtio_console failover net_failover virtio_net llc stp bridge; do
    /bin/busybox insmod "$moddir/$module.ko" || echo "insmod failed: $module"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 up
brctl addbr br0 && brctl addif br0 eth0
ifconfig br0 192.168.1.1 netmask 255.255.255.0 up
ifconfig -a
if [ -c /dev/vport0p1 ]; then
    exec 3>/dev/vport0p1
else
    exec 3>/dev/console
fi
(
    echo "B10-20: observation channel"
    for delay in 5 10 15 15 15 15 15 15 15 15 15; do
        sleep "$delay"
        if [ -d /sys/class/net/eth0 ] && pidof lighttpd >/dev/null; then
            ifconfig eth0 up
            [ -d /sys/class/net/br0 ] || brctl addbr br0
            [ -e /sys/class/net/br0/brif/eth0 ] || brctl addif br0 eth0
            ifconfig br0 192.168.1.1 netmask 255.255.255.0 up
        fi
        echo "=== SNAPSHOT ==="
        cat /proc/uptime
        cat /proc/1/comm
        ifconfig -a
        brctl show
        ps
        cat /proc/modules
        ls -ld /tmp/config /var/run /etc/passwd /tmp/config/passwd
        echo "=== NETSTAT ==="
        netstat -lntup
        echo "=== END NETSTAT ==="
        if [ -f /var/log/lighttpd/error.log ]; then tail -20 /var/log/lighttpd/error.log; fi
        echo "=== END SNAPSHOT ==="
    done
) >&3 2>&1 &
exec 3>&-
umount -l /dev
umount /sys
umount /proc
echo "B10-20: exec /init as PID 1"
exec /init
