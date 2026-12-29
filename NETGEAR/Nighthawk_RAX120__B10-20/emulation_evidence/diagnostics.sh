#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo "B10-20: loading QEMU virt devices for original /init"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
moddir=/lib/modules/$(uname -r)
mkdir -p "$moddir"
cp /lab/*.ko "$moddir/"
for module in virtio_mmio virtio-rng virtio_console failover net_failover virtio_net llc stp bridge mtd lab_config; do
    /bin/busybox insmod "$moddir/$module.ko" || echo "insmod failed: $module"
done
# Extra lighttpd logging in this disposable initramfs, no changes to routing.
cat >>/etc/lighttpd/lighttpd.conf <<'LOGGING'

server.breakagelog = "/var/log/lighttpd/child.log"
debug.log-request-handling = "enable"
debug.log-file-not-found = "enable"
LOGGING
# eth0 is the only connected NIC. Provide the other five names expected by RAX120.
# No host backends for eth1..eth5. The real firmware creates and addresses its bridges.
/bin/busybox insmod "$moddir/dummy.ko" numdummies=5
for n in 1 2 3 4 5; do
   d=dummy$((n-1))
   ip link set dev "$d" name "eth$n" || ip link add name "eth$n" type dummy
done
cat /proc/mtd
ifconfig -a
sleep 1
ls -l /sys/class/virtio-ports/ /dev/vport* 
channel=/dev/console
for f in /dev/vport*p1; do
   if [ -c "$f" ]; then channel=$f; break; fi
done
echo "B10-20: observer on $channel"
exec 3>"$channel"
(
    echo "B10-20: observation channel"
    for delay in 5 10 15 15 15 15 15 15 15 15 15 15 15 15 15 15 15; do
        sleep "$delay"
        echo "=== SNAPSHOT ==="
        cat /proc/uptime
        cat /proc/1/comm
        ifconfig -a
        brctl show
        ps
        echo "lan_ipaddr=$(/bin/config get lan_ipaddr)"
        cat /proc/mtd
        cat /proc/modules
        ls -ld /tmp/config /var/run /etc/passwd /tmp/config/passwd
        echo "=== NETSTAT ==="
        netstat -lntup
        echo "=== END NETSTAT ==="
        if [ -f /var/log/lighttpd/error.log ]; then
            echo "=== LIGHTTPD ==="
            tail -72 /var/log/lighttpd/error.log
            echo "=== STDERR ==="
            [ ! -f /var/log/lighttpd/child.log ] || tail -45 /var/log/lighttpd/child.log
            ls -ld /www /www/index.htm /tmp/firmware_region /tmp/lang_file /tmp/board_model_id /tmp/board_hw_id /tmp/mnt
        fi
        echo "=== END SNAPSHOT ==="
    done
) >&3 2>&1 &
exec 3>&-
umount -l /dev
umount /sys
umount /proc
echo "B10-20: exec /init as PID 1"
exec /init
