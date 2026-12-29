#!/bin/sh
# /init of the lab guest (BusyBox initramfs). Brings up the environment the
# vendor init.rc expects and then runs the vendor's own /dnake/bin/init.rc with
# Android mksh -x. Afterwards a lab shell is exposed on TCP 5555 so that the PoC
# commands can be typed in over the host-forwarded port.
export PATH=/system/bin:/bin:/sbin:/usr/bin:/usr/sbin
export ANDROID_ROOT=/system ANDROID_DATA=/data HOME=/root TZ=GMT0
umask 022
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/block /dev/socket /dev/shm /data/local/tmp /data/property
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /tmp
mount -t tmpfs tmpfs /dev/shm
ln -s /proc/self/fd /dev/fd
ulimit -c 0
echo '--- B16-24 lab guest init ---'
uname -a
for m in virtio_mmio virtio-rng failover net_failover virtio_net virtio_blk; do
    insmod "/mods/$m.ko" || echo "module failed: $m"
done
sleep 1
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.1.90 netmask 255.255.255.0 up
# lab stand-ins (nothing in /dnake is modified):
#  /dnake/data       tmpfs (device: ext4 on /dev/block/nandf)
#  /dev/block/nande  first virtio disk, a real block device standing in for the
#                    NAND partition bas_upd writes the update image to
mount -t tmpfs -o size=192m tmpfs /dnake/data
[ -b /dev/vda ] && ln -s /dev/vda /dev/block/nande
# empty KitKat property area (no device settings are supplied)
dd if=/dev/zero of=/dev/__properties__ bs=131072 count=1
printf '\024\000\000\000\000\000\000\000PROP\253\320\156\374' | dd of=/dev/__properties__ conv=notrunc
chmod 0444 /dev/__properties__
echo '--- original /dnake/bin/init.rc begins (mksh -x) ---'
( /system/bin/sh -x /dnake/bin/init.rc; echo "init.rc rc=$?" ) &
export LD_LIBRARY_PATH=/dnake/lib:/system/lib
export PATH=$PATH:/dnake/bin
# lab shell on TCP 5555 (one shell per connection), plus a 25 min safety poweroff
( sleep 1500; echo '--- lab safety poweroff ---'; poweroff -f ) &
sleep 3
echo '--- lab shell listening on 0.0.0.0:5555 ---'
while true; do busybox nc -ll -p 5555 -e /bin/sh; done &
wait
