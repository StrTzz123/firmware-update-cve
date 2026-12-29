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
# Expose a synthetic board revision in the guest only. Keep real sysfs reachable.
# The vendor script itself selects its packaged defaults. No SMC or switching ASIC is provided.
if [ ! -r /sys/kernel/baikal-smc-hw-rev/hw_rev ]; then
    mkdir -p /tmp/lab-kernel /tmp/lab-kernel-view/baikal-smc-hw-rev
    if mount -o bind /sys/kernel /tmp/lab-kernel; then
        for path in /tmp/lab-kernel/*; do ln -s "$path" /tmp/lab-kernel-view/; done
        echo 1.0 > /tmp/lab-kernel-view/baikal-smc-hw-rev/hw_rev
        mount -o bind /tmp/lab-kernel-view /sys/kernel
        echo "LAB synthetic revision $(cat /sys/kernel/baikal-smc-hw-rev/hw_rev)"
    fi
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
       3) sleep 45 ;;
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
        echo "=== LAB VENDOR ==="
        for path in /proc/[0-9]*/comm; do
            read name < "$path" || continue
            case "$name" in
              qdman|qdipc|qdsnic)
                dir=$(dirname "$path")
                echo "$name $dir"
                grep -E '^(Name|State|Pid|PPid|Threads):' "$dir/status"
                cat "$dir/wchan"; echo
                ;;
            esac
        done
        echo "=== LAB VENDOR END ==="
        cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
        echo "=== LAB UNIX ==="
        ss -lxnp
        echo "=== LAB UNIX END ==="
        for f in /var/log/messages /var/log/syslog /var/log/frr/start.log /var/log/frr/frr.log /var/log/qdipc.log /var/log/qdsnic.log /var/log/qdman_init.log /var/log/init.log; do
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
