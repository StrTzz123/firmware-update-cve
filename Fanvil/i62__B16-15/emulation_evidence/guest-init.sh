#!/bin/sh
# initramfs bootstrap only. The boot scripts themselves are from the firmware.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/config
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo "=== B16-15 pre-init (virt) ==="
uname -a
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do
    insmod /lab/$m.ko
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.1.179 netmask 255.255.255.0 up
mkdir -p /userdata/cfg /userdata/vdsp /userdata/etc/user /userdata/etc/default
# Collect from the boot console without requiring an interactive guest login.
(
  for delay in 6 12 25 25 35; do
    sleep "$delay"
    echo
    echo "=== B16 SNAP $delay ==="
    cat /proc/uptime
    echo "=== B16 PS ==="
    ps
    echo "=== B16 NET ==="
    netstat -lntup
    cat /proc/net/tcp /proc/net/udp
    echo "=== B16 IF ==="
    ifconfig -a
    echo "=== B16 FS ==="
    cat /proc/mounts
    ls -l /config/board.ini /customer/bin/I10V
    echo "postdetect:"
    cat /var/run/postdetect
    echo "=== B16 END ==="
  done
) &
echo "=== exec /sbin/init ==="
exec /sbin/init
