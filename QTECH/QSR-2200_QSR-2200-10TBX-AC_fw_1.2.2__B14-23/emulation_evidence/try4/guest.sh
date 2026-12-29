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
    if mount -t vfat /dev/mmcblk0p1 /boot; then
        echo 90000000000001423 | /qtech/get_serial_cfg -y
        echo 02:14:23:00:00:10 | /qtech/get_macs_cfg -y -p 02:14:23
        umount /boot
    fi
fi
mkdir -p /var/log/frr
touch /var/log/frr/frr.log
chown frr:frr /var/log/frr /var/log/frr/frr.log
# Select one of the two packaged factory profiles if the board revision is unavailable.
if [ ! -r /sys/kernel/baikal-smc-hw-rev/hw_rev ] && [ ! -e /etc/default-config ]; then
    cp /etc/default-config-gt-0-0 /etc/default-config
    echo "LAB selected packaged default-config-gt-0-0"
fi
echo "=== LAB PREP END ==="
(
for round in 1 2 3; do
    case "$round" in
       1) sleep 10 ;;
       2)
          i=0
          while [ ! -f /tmp/lab-sysinit-complete ] && [ "$i" -lt 75 ]; do
              sleep 2
              i=$((i+1))
          done
          if [ -f /tmp/lab-sysinit-complete ]; then echo 'LAB qtech/start.sh returned'; else echo 'LAB sysinit wait expired'; fi
          sleep 8
          dev=eth2
          if [ -d /sys/class/net/mgmt0 ]; then dev=mgmt0; fi
          echo "Adding QEMU management address on $dev"
          ip link set "$dev" up
          ip addr add 10.0.2.15/24 dev "$dev"
          sleep 3
          ;;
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
    if [ "$round" = 3 ]; then
        echo "=== LAB DETAILS ==="
        ls -l /var/log /var/log/frr /var/run/qdman
        cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
        echo "=== LAB UNIX ==="
        ss -lxnp
        echo "=== LAB UNIX END ==="
        for f in /var/log/messages /var/log/syslog /var/log/frr/start.log /var/log/frr/frr.log /var/log/qdman_init.log /var/log/init.log; do
            if [ -f "$f" ]; then echo "==== $f ===="; tail -100 "$f"; fi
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
