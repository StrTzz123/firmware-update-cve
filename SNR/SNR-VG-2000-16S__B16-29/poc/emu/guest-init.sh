#!/bin/sh
# Lab init for B16-29 (rdinit=/init). It plays the role of the device base system that the update
# package does not contain (kernel modules, flash mounts, board /proc stand-ins) and then calls the
# vendor boot script /flash/etc/rc.start, exactly as the device init does. Everything from
# "=== vendor rc.start ===" on is vendor code: rc.start -> /flash/apps/startapp.sh -> unzipapp ->
# /tmp/app (the vendor application, unmodified).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin HOME=/root
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
ulimit -c 0
echo "=== LAB BOOT ==="
uname -a
for i in virtio_mmio failover net_failover virtio_net virtio-rng virtio_blk crc16 crc32c_generic mbcache jbd2 ext4; do
    insmod /kmods/$i.ko
done
insmod /kmods/softdog.ko soft_margin=90 soft_noboot=1
ls -l /dev/watchdog*

# Three persistent virtio disks stand in for the flash partitions (/flash, /backup, /userfs).
n=0
while { [ ! -b /dev/vda ] || [ ! -b /dev/vdb ] || [ ! -b /dev/vdc ]; } && [ $n -lt 30 ]; do
    sleep 1; n=$((n+1))
done
mnt_ok=1
for pair in vda:/mnt/flash vdb:/mnt/backup vdc:/mnt/userfs; do
    dev=${pair%%:*}; dir=${pair#*:}
    mkdir -p $dir
    mount -t ext4 -o sync /dev/$dev $dir || mnt_ok=0
done
if [ $mnt_ok -eq 1 ]; then
    n=$(cat /mnt/backup/bootcount 2>/dev/null); n=${n:-0}; n=$((n+1)); echo $n > /mnt/backup/bootcount
    if [ ! -e /mnt/flash/.seeded ]; then
        cp -a /flash/. /mnt/flash/; cp -a /backup/. /mnt/backup/; cp -a /userfs/. /mnt/userfs/
        touch /mnt/flash/.seeded
        sync
        echo "LAB_DISK seeded on first boot"
    fi
    mount -o bind /mnt/flash /flash
    mount -o bind /mnt/backup /backup
    mount -o bind /mnt/userfs /userfs
    echo "LAB_DISK mounted, this is boot #$n"
else
    echo "LAB_DISK mount FAILED (no persistence across reboot)"
fi

# operator channel of the lab (NOT part of the firmware): one shell per TCP connection on 5555
nc -ll -p 5555 -e /bin/sh &

ifconfig lo up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up

# --- board files from the Codex pass: the vendor application stops on a different /proc/version,
#     so a text stand-in is bound over it (kernel stays 6.1.0-50-armmp) ---
echo 'Linux version 4.4.143 (builder@lab) (gcc version 6.3.1 20170404 (Linaro GCC 6.3-2017.05) ) #1 SMP PREEMPT Fri May 31 16:16:47 CST 2024' > /opt/legacy-version
mount -o bind /opt/legacy-version /proc/version
cat /proc/version
/opt/board-init.sh

echo "=== vendor rc.start (sha256 $(sha256sum < /flash/etc/rc.start | cut -c1-16)) ==="
cd /
/flash/etc/rc.start &
rc=$!
echo "rc.start pid=$rc"
n=0
while [ $n -lt 100 ]; do
    if netstat -lnt 2>/dev/null | grep -qE ':80[[:space:]]'; then
        sleep 4
        echo "LAB_READY uptime=$(cut -d' ' -f1 /proc/uptime) app_pid=$(pidof app)"
        break
    fi
    sleep 2; n=$((n+1))
done
echo "=== LAB SNAPSHOT ==="
echo "rc.start sha256 $(sha256sum < /flash/etc/rc.start)"
ls -l /backup/apps/
ls -l /flash/etc/rc.start /flash/apps/startapp.sh /flash/apps/package/upgrade
if [ -f /backup/apps/poc_marker.txt ]; then echo "POC_MARKER_BEGIN"; cat /backup/apps/poc_marker.txt; echo "POC_MARKER_END"; fi
echo "=== LAB SNAPSHOT END ==="
# PID 1 must stay alive
while true; do sleep 3600; done
