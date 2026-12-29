#!/bin/sh
# Lab init for B08-18 (rdinit=/lab/init.sh). It plays the role of the device base system that the
# update package does not contain: busybox init, kernel modules, flash mounts and the call to the
# vendor boot script /flash/etc/rc.start. Everything after "=== rc.start ===" is vendor code:
# rc.start -> /flash/apps/startapp.sh -> unzipapp -> /tmp/app (vendor application, unmodified).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin HOME=/root LC_ALL=C
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s
mount -t proc proc /proc
mount -t sysfs sys /sys
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
ulimit -c 0
echo "LAB_BOOT_BEGIN uptime=$(cut -d' ' -f1 /proc/uptime)"
for m in virtio_mmio virtio-rng failover net_failover virtio_net virtio_blk crc16 crc32c_generic mbcache jbd2 ext4; do
    insmod /lab/$m.ko 2>&1
done
n=0; while [ ! -b /dev/vda -a $n -lt 30 ]; do sleep 1; n=$((n+1)); done
sleep 1
ip link set lo up
ip link set eth0 up
ip addr add 192.168.0.1/24 dev eth0
# operator channel of the lab (NOT part of the firmware): one shell per TCP connection on 5555
nc -ll -p 5555 -e /bin/sh &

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

# --- board files from the Codex pass: the package kernel modules are built for the vendor
#     4.4.143 kernel; the application stops on a different /proc/version and on missing
#     board-specific /proc files, so text stand-ins are provided (kernel stays 6.1.0-50-armmp) ---
mkdir /run/linux-proc
mount -o bind /proc /run/linux-proc
mount -t tmpfs tmpfs /proc
for path in /run/linux-proc/*; do
    case "${path##*/}" in version|[0-9]*) continue ;; esac
    ln -s "$path" "/proc/${path##*/}"
done
echo 'Linux version 4.4.143 (lab@qemu) (gcc version 6.4.0 (Buildroot 2018.02-rc3-g9619d32) ) #1 SMP PREEMPT Mon Dec 14 15:49:20 CST 2026' >/proc/version
for kv in resistance_flag=0 board_version=6 port_num=32 with_dtu=0 second_flash_type=spinor; do
    echo "${kv#*=}" > "/proc/${kv%=*}"
done
refresh_pids() {
    for path in /run/linux-proc/[0-9]*; do ln -snf "$path" "/proc/${path##*/}"; done
}
refresh_pids
# three dependency names of the application that the package does not ship: SONAME-only placeholders
cp /lab/compat/* /lib/

if [ -e /lab/skip_vendor ]; then echo "LAB_MINI_READY"; while true; do sleep 3600; done; fi

export LD_BIND_NOW=1
insmod /lab/softdog.ko soft_margin=120 soft_noboot=1
echo "=== LAB: starting vendor boot script /flash/etc/rc.start (sha256 $(sha256sum < /flash/etc/rc.start | cut -c1-16)) ==="
/flash/etc/rc.start &
while true; do refresh_pids; wait; sleep 1; done &
for n in $(seq 1 120); do
    if netstat -lnt 2>/dev/null | grep -Eq ':(80|443)[[:space:]]'; then
        sleep 5
        echo "LAB_READY uptime=$(cut -d' ' -f1 /proc/uptime) app_pid=$(pidof app)"
        break
    fi
    sleep 2
done
# PID 1 must stay alive
while true; do sleep 3600; done
