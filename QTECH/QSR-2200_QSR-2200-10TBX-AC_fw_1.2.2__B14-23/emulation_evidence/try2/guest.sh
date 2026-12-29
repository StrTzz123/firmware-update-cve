#!/bin/sh
# Additional sysinit action, only in QEMU with a freshly generated virtual SD card.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "=== LAB PREP ==="
uname -a
sh /load-modules
sleep 1
cat /proc/partitions
ip -br link
if [ -b /dev/mmcblk0p3 ] && [ "$(cat /sys/block/mmcblk0/size)" = 1048576 ]; then
    mkdosfs -F 32 /dev/mmcblk0p1
    mkfs.ext3 -F -q /dev/mmcblk0p2
    mkfs.ext3 -F -q /dev/mmcblk0p3
    if mount -t vfat /dev/mmcblk0p1 /boot; then
        echo 90000000000001423 | /qtech/get_serial_cfg -y
        echo 02:14:23:00:00:10 | /qtech/get_macs_cfg -y -p 02:14:23
        umount /boot
    fi
fi
# No credentials or system configuration are supplied in the blank partitions.
echo "=== LAB PREP END ==="
(
for round in 1 2 3; do
    case "$round" in
       1) sleep 10 ;;
       2) sleep 15 ;;
       3) sleep 23 ;;
    esac
    echo "=== LAB STATS $round ==="
    cat /proc/uptime
    cat /proc/mounts
    ps
    echo "=== LAB LINKS $round ==="
    ip -br addr
    ip route
    echo "=== LAB SOCKETS $round ==="
    ss -lnutp
    echo "=== LAB SOCKETS END $round ==="
    if [ "$round" = 1 ]; then
        # Install a local isolated management address after taking the first snapshot.
        dev=eth2
        if [ -d /sys/class/net/mgmt0 ]; then dev=mgmt0; fi
        echo "Adding QEMU management address on $dev"
        ip link set "$dev" up
        ip addr add 10.0.2.15/24 dev "$dev"
    fi
    if [ "$round" = 3 ]; then
        echo "=== LAB DETAILS ==="
        ls -l /var/log /var/log/frr /var/run/qdman
        for f in /var/log/messages /var/log/syslog /var/log/frr/start.log /var/log/qdman_init.log /var/log/init.log; do
            if [ -f "$f" ]; then echo "==== $f ===="; tail -60 "$f"; fi
        done
        echo "=== LAB DMESG ==="
        dmesg
        echo "=== LAB DMESG END ==="
        sync
    fi
    echo "=== LAB COMPLETE $round ==="
done
) </dev/null >/dev/console 2>&1 &
exit 0
